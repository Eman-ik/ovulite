"""Administrative user management.

Until this existed, adding a user or changing a role meant opening Postgres:
``/auth/register`` is self-service signup, and nothing else touched the users
table. That made the whole RBAC design unusable in practice — roles could be
designed but not assigned.

Every endpoint is admin-only and organization-scoped. Two safety rules are
enforced here rather than left to the caller, because both are easy to trip and
expensive to undo:

* an admin cannot deactivate or demote their own account — that is how an
  organization locks itself out;
* the last remaining active admin cannot be removed or demoted, for the same
  reason one step removed.

Deactivation is used instead of deletion. A user row is referenced by audit
events and by the ``last_login`` history, and deleting it would break the record
of who did what.
"""

import math
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    DATA_MANAGER_ROLES,
    ADMIN_ROLES,
    CANONICAL_ROLES,
    ET_WRITE_ROLES,
    LAB_WRITE_ROLES,
    PREDICTION_RUN_ROLES,
    require_role,
)
from app.auth.security import hash_password
from app.database import get_db
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.organization import OrganizationMembership
from app.models.pregnancy_check import PregnancyCheck
from app.models.protocol_log import ProtocolLog
from app.models.user import User
from app.schemas.admin import (
    AdminApproval,
    AdminDecision,
    AdminPasswordReset,
    AdminUserCreate,
    AdminUserResponse,
    AdminUserUpdate,
    RoleDescriptor,
)
from app.schemas.common import PaginatedResponse
from app.services import system_status
from app.services.audit import record
from app.services.update_rules import checked_changes
from app.services.versions import EXPECTED_VERSION, check_version
from app.services.user_email import refuse_if_taken

router = APIRouter()

ROLE_LABELS: dict[str, tuple[str, str]] = {
    "admin": ("Administrator", "Full access, including user management and all clinical data."),
    "organization_admin": ("Organization Admin", "The same access as Administrator."),
    "embryologist": ("Embryologist / Lab", "Owns OPU, IVM, IVF and embryo records. Can run predictions."),
    "veterinarian": ("Veterinarian / ET", "Owns recipients, transfers, pregnancy checks and outcomes."),
    "et team": ("ET Team", "Records transfers, pregnancy checks and outcomes."),
    "researcher": ("Researcher / Analyst", "Read-only across clinical data, plus analytics and model evaluation."),
    "viewer": ("Viewer", "Read-only. Cannot edit any record."),
}


def _owned(user_id: int, db: Session, actor: User) -> User:
    user = (
        db.query(User)
        .filter(User.user_id == user_id, User.organization_id == actor.organization_id)
        .first()
    )
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _other_active_admins(db: Session, actor: User, excluding: int) -> int:
    return (
        db.query(User)
        .filter(
            User.organization_id == actor.organization_id,
            User.role.in_(ADMIN_ROLES),
            User.active.is_(True),
            User.user_id != excluding,
        )
        .count()
    )


def _guard_last_admin(target: User, db: Session, actor: User, action: str) -> None:
    if target.role in ADMIN_ROLES and target.active and _other_active_admins(db, actor, target.user_id) == 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot {action} the last active administrator — the organization would be locked out.",
        )


def _guard_self(target: User, actor: User, action: str) -> None:
    if target.user_id == actor.user_id:
        raise HTTPException(
            status_code=409,
            detail=f"You cannot {action} your own account. Ask another administrator.",
        )


@router.get("/system-status")
def read_system_status(db: Session = Depends(get_db), _admin: User = Depends(require_role(*ADMIN_ROLES))) -> dict:
    """SRS REL-12: what is working just now: the database, each model, the literature runtime, the image store and email."""
    return system_status.status(db)


@router.get("/configuration")
def configuration_values(db: Session = Depends(get_db), _actor: User = Depends(require_role(*ADMIN_ROLES))) -> dict:
    """SRS MAINT-8: every configurable value of SRS Appendix F, its default, who changes it, where the code keeps it
    and its value now; and every change recorded since (app/services/configuration.py). Nothing here sets a value."""
    from app.services import configuration

    return {"values": configuration.listing(), "changes": configuration.changes(db)}


@router.get("/roles", response_model=list[RoleDescriptor])
def list_roles(_actor: User = Depends(require_role(*ADMIN_ROLES))):
    """The assignable roles and what each one grants.

    Derived from the same tuples the dependencies enforce, so the picker cannot
    drift away from what the API actually allows.
    """
    return [
        RoleDescriptor(
            role=role,
            label=ROLE_LABELS.get(role, (role.title(), ""))[0],
            description=ROLE_LABELS.get(role, (role, ""))[1],
            can_write_lab=role in LAB_WRITE_ROLES,
            can_write_et=role in ET_WRITE_ROLES,
            can_run_predictions=role in PREDICTION_RUN_ROLES,
            is_admin=role in ADMIN_ROLES,
        )
        for role in CANONICAL_ROLES
    ]


@router.get("/users", response_model=PaginatedResponse[AdminUserResponse])
def list_users(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(25, ge=1, le=100),
    include_inactive: bool = Query(True),
    role: str | None = Query(None),
    search: str | None = Query(None, description="Matches username, full name or email"),
    approval_status: Literal["pending", "rejected"] | None = Query(
        None, description="Sign-ups waiting for, or refused by, an administrator (SRS FR1.18: the count waiting)"),
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(*ADMIN_ROLES)),
):
    q = db.query(User).filter(User.organization_id == actor.organization_id)
    if approval_status:
        q = q.filter(User.memberships.any(
            (OrganizationMembership.organization_id == actor.organization_id)
            & (OrganizationMembership.status == approval_status)))
    if not include_inactive:
        q = q.filter(User.active.is_(True))
    if role:
        q = q.filter(User.role == role)
    if search:
        pattern = f"%{search.strip()}%"
        q = q.filter(
            User.username.ilike(pattern)
            | User.full_name.ilike(pattern)
            | User.email.ilike(pattern)
        )
    total = q.count()
    items = q.order_by(User.username).offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=items, total=total, page=page, page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/users/{user_id}", response_model=AdminUserResponse)
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(*ADMIN_ROLES)),
):
    return _owned(user_id, db, actor)


@router.post("/users", response_model=AdminUserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminUserCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(*ADMIN_ROLES)),
):
    # Username uniqueness is global, not per-organization, because it is the
    # login identifier.
    if db.query(User).filter(User.username == payload.username).first() is not None:
        raise HTTPException(status_code=409, detail=f"Username '{payload.username}' is taken.")
    refuse_if_taken(db, payload.email)  # SRS FR1.11

    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
        full_name=payload.full_name,
        email=payload.email,
        active=payload.active,
        organization_id=actor.organization_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.put("/users/{user_id}", response_model=AdminUserResponse)
def update_user(
    user_id: int,
    payload: AdminUserUpdate,
    version: int | None = EXPECTED_VERSION,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(*ADMIN_ROLES)),
):
    target = _owned(user_id, db, actor)
    check_version(db, target, version)  # SRS REL-8 (Phase 4f): a save over a newer change is refused, naming it
    # SRS FR1.14: an account is active or not, and has a role; an empty value would deactivate it (or remove its
    # role) past the guards below, so it is refused, not read as "no change".
    for field in ("active", "role", "data_manager"):
        if field in payload.model_fields_set and getattr(payload, field) is None:
            raise HTTPException(status_code=422, detail=f"'{field}' cannot be empty: leave it out to keep it as it is.")
    changes = checked_changes(target, payload, AdminUserCreate)
    # SRS FR2.26 (migration 046): an administrator lets a member of staff who writes records import files; a viewer
    # or a researcher never may, and an account given either role stops being one.
    if (changes.get("role") or target.role) not in (*ADMIN_ROLES, *DATA_MANAGER_ROLES):
        if changes.get("data_manager"):
            raise HTTPException(status_code=422, detail="Only a member of staff who writes records can be a data "
                                                        "manager: not a viewer or a researcher (SRS FR2.26).")
        if target.data_manager or "data_manager" in changes:
            changes["data_manager"] = False
    if "email" in changes:
        refuse_if_taken(db, changes["email"], exclude_user_id=target.user_id)  # SRS FR1.11
    if changes.get("active") and target.approval_status != "approved":
        raise HTTPException(
            status_code=409,
            detail="This account is a sign-up awaiting approval; approve it instead of activating it.",
        )

    losing_admin = (
        ("role" in changes and changes["role"] not in ADMIN_ROLES)
        or changes.get("active") is False
    )
    if losing_admin:
        _guard_self(target, actor, "demote or deactivate")
        _guard_last_admin(target, db, actor, "demote or deactivate")

    for field, value in changes.items():
        setattr(target, field, value)
    db.commit()
    db.refresh(target)
    return target


def _sign_up_membership(target: User, db: Session) -> OrganizationMembership | None:
    return (
        db.query(OrganizationMembership)
        .filter(OrganizationMembership.user_id == target.user_id,
                OrganizationMembership.organization_id == target.organization_id)
        .first()
    )


def _decided(membership: OrganizationMembership, actor: User, note: str | None) -> None:
    """SRS FR1.18: who decided a sign-up, when, and the note they gave (kept on the membership, not in the audit
    trail, which holds no values)."""
    membership.decision_note = (note or "").strip() or None
    membership.decided_at = datetime.now(timezone.utc)
    membership.decided_by_user_id = actor.user_id


@router.post("/users/{user_id}/approve", response_model=AdminUserResponse)
def approve_user(
    user_id: int,
    payload: AdminApproval | None = None,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(*ADMIN_ROLES)),
):
    """Approve a pending sign-up: the account becomes active, as a viewer.

    Self sign-up creates accounts that can do nothing until this is called (owner decision, 2026-11-01). Approval grants
    the viewer role only (FR1.18): a person who signs up is an outside prospect, and a staff role is a separate change,
    made afterwards with Edit and audited as a role change (FR1.19). Recorded as its own audit action.
    """
    target = _owned(user_id, db, actor)
    membership = _sign_up_membership(target, db)
    if membership is None or membership.status not in ("pending", "rejected"):  # a refusal can be reversed
        raise HTTPException(status_code=409, detail="This account is not awaiting approval.")
    if payload is not None and payload.role and payload.role != "viewer":
        raise HTTPException(
            status_code=422,
            detail="Approving a sign-up grants the viewer role. Give a staff role afterwards, with Edit.",
        )
    target.role = "viewer"
    target.active = True
    membership.status = "active"
    membership.role = target.role
    _decided(membership, actor, payload.note if payload is not None else None)  # SRS FR1.18
    record(db, "admin.user.approved", actor=actor, target_type="user", target_id=target.user_id,
           detail={"username": target.username, "role": target.role},
           message=f"Sign-up approved for {target.username} as {target.role}")
    db.commit()
    db.refresh(target)
    return target


@router.post("/users/{user_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
def reject_user(
    user_id: int,
    payload: AdminDecision | None = None,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(*ADMIN_ROLES)),
):
    """Refuse a pending sign-up. The account stays inactive and is no longer listed as awaiting approval."""
    target = _owned(user_id, db, actor)
    membership = _sign_up_membership(target, db)
    if membership is None or membership.status != "pending":
        raise HTTPException(status_code=409, detail="This account is not awaiting approval.")
    membership.status = "rejected"
    target.active = False
    _decided(membership, actor, payload.note if payload is not None else None)  # SRS FR1.18
    record(db, "admin.user.rejected", actor=actor, target_type="user", target_id=target.user_id,
           detail={"username": target.username}, message=f"Sign-up rejected for {target.username}")
    db.commit()
    return None


@router.post("/users/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    user_id: int,
    payload: AdminPasswordReset,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(*ADMIN_ROLES)),
):
    """Set a new password for another user.

    Recorded as its own audit action rather than folded into a general update,
    so a credential change is never invisible inside a name edit.
    """
    target = _owned(user_id, db, actor)
    target.password_hash = hash_password(payload.new_password)
    # SRS FR1.10: the user sets a new password at the next sign-in. A reset also lifts a sign-in lock (FR1.6).
    target.must_change_password = True
    target.failed_login_count = 0
    target.locked_until = None
    db.commit()
    record(
        db,
        "admin.password.reset",
        actor=actor,
        target_type="user",
        target_id=target.user_id,
        detail={"username": target.username},
        message=f"Password reset for {target.username}",
    )
    db.commit()
    return None


@router.post("/users/{user_id}/unlock", response_model=AdminUserResponse)
def unlock_user(
    user_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(*ADMIN_ROLES)),
):
    """Lift a sign-in lock left by repeated failed sign-ins (SRS BR1.6). Audited, like every account change."""
    target = _owned(user_id, db, actor)
    target.failed_login_count = 0
    target.locked_until = None
    db.commit()
    record(
        db,
        "admin.user.unlocked",
        actor=actor,
        target_type="user",
        target_id=target.user_id,
        detail={"username": target.username},
        message=f"Sign-in lock lifted for {target.username}",
    )
    db.commit()
    db.refresh(target)
    return target


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_user(
    user_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(*ADMIN_ROLES)),
):
    """Deactivate. The row is never deleted — audit history points at it."""
    target = _owned(user_id, db, actor)
    _guard_self(target, actor, "deactivate")
    _guard_last_admin(target, db, actor, "deactivate")
    target.active = False
    db.commit()
    return None


# ── Voided records (SRS FR2.47, migration 026) ──────────────────────────────

VOIDED_KINDS = (("transfer", ETTransfer, "transfer_id"), ("embryo", Embryo, "embryo_id"),
                ("opu_session", OPUSession, "opu_id"), ("ivf_batch", IVFBatch, "ivf_batch_id"),
                ("pregnancy_check", PregnancyCheck, "check_id"), ("treatment_log", ProtocolLog, "log_id"))


@router.get("/voided")
def list_voided(db: Session = Depends(get_db), actor: User = Depends(require_role(*ADMIN_ROLES))) -> dict:
    """Records voided as entered in error: left out of every list and count, kept here for administrators."""
    org = actor.organization_id
    names = dict(db.query(User.user_id, User.username).filter(User.organization_id == org).all())
    items = []
    for kind, model, key in VOIDED_KINDS:
        rows = (db.query(model).execution_options(include_voided=True)
                .filter(model.organization_id == org, model.voided_at.isnot(None)).all())
        items += [{"kind": kind, "id": getattr(r, key),
                   "label": f"ET {r.et_number}" if kind == "transfer" and r.et_number is not None else None,
                   "voided_at": r.voided_at, "voided_by": names.get(r.voided_by_user_id), "reason": r.void_reason}
                  for r in rows]
    items.sort(key=lambda item: item["voided_at"], reverse=True)
    return {"items": items, "total": len(items)}


@router.get("/page-visits")
def page_visit_counts(period: Literal["day", "week", "month"] = Query("week"), date_from: date | None = Query(None),
                      date_to: date | None = Query(None), db: Session = Depends(get_db),
                      current_user: User = Depends(require_role(*ADMIN_ROLES))) -> dict:
    """SRS FR7.34: how the public pages are used, as counts by page and period. Administrators only; no visitor is named."""
    from app.services import page_visits

    return page_visits.summary(db, date_from, date_to, period)
