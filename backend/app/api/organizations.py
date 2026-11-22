"""Organization and invitation endpoints."""

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.security import invitation_token_digest
from app.auth.dependencies import canonical_role, get_current_organization, get_current_user, require_role
from app.database import get_db
from app.models.audit_event import INVITATION_CANCELLED, INVITATION_CREATED
from app.models.organization import Organization, OrganizationInvitation, OrganizationMembership
from app.models.user import User
from app.services.audit import record
from app.schemas.organization import (
    OrganizationInvitationCreate,
    OrganizationInvitationResponse,
    OrganizationInvitationSummary,
    OrganizationMembershipResponse,
    OrganizationResponse,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])

# SRS FR1.19, Appendix F: an invitation link works for 7 days. Staff are invited; viewers (outside prospects) sign up
# themselves and wait for approval.
INVITATION_LIFETIME = timedelta(days=7)
INVITABLE_ROLES = ("admin", "embryologist", "veterinarian", "researcher")


def _require_own_organization(current_user: User, organization_id: int, action: str) -> None:
    """Members and invitations are managed by the organization's own admins only.

    `admin` used to pass for any organization_id. But admin is a per-organization role, and anyone could become one of
    a new organization through /auth/register-organization (since retired: OVULITE runs as one organization), so
    that let a stranger list organization 1's members and plant admin invitations in it.
    """
    if current_user.organization_id != organization_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"You cannot {action} another organization",
        )


@router.get("/me", response_model=OrganizationResponse)
def get_my_organization(
    organization: Organization = Depends(get_current_organization),
) -> Organization:
    return organization


@router.post(
    "/{organization_id}/invitations",
    response_model=OrganizationInvitationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role("admin", "organization_admin"))],
)
def create_invitation(
    organization_id: int,
    payload: OrganizationInvitationCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OrganizationInvitationResponse:
    """Invite a member of staff. The answer holds the link's token, shown this once; the server keeps only its digest.

    The token used to be a stored uuid, the role any string and the expiry whatever the caller chose; nothing could
    accept an invitation. Now the role must be a staff role, the link works for 7 days, and /auth/invitations accepts it.
    """
    _require_own_organization(current_user, organization_id, "manage invitations for")

    organization = db.query(Organization).filter(Organization.organization_id == organization_id).first()
    if organization is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    role = canonical_role(payload.role)
    if role not in INVITABLE_ROLES:
        raise HTTPException(status_code=422, detail="Invite staff as administrator, embryologist, veterinarian or "
                                                    "researcher. Viewers sign up themselves and wait for approval.")
    email = str(payload.email).strip()
    if db.query(User).filter(func.lower(User.email) == func.lower(email)).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")
    now = datetime.now(timezone.utc)
    for open_invitation in (
        db.query(OrganizationInvitation)
        .filter(OrganizationInvitation.organization_id == organization_id,
                func.lower(OrganizationInvitation.email) == func.lower(email),
                OrganizationInvitation.status == "pending")
        .all()
    ):
        expires = open_invitation.expires_at
        if (expires if expires.tzinfo else expires.replace(tzinfo=timezone.utc)) > now:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                                detail="This email already has an open invitation. Cancel it to send a new one.")

    token = secrets.token_urlsafe(32)
    invitation = OrganizationInvitation(
        organization_id=organization_id,
        email=email,
        role=role,
        invited_by_user_id=current_user.user_id,
        token=invitation_token_digest(token),
        status="pending",
        expires_at=now + INVITATION_LIFETIME,
        notes=payload.notes,
    )
    db.add(invitation)
    db.flush()
    record(db, INVITATION_CREATED, actor=current_user, target_type="invitation", target_id=invitation.invitation_id,
           request=request, detail={"role": role})
    db.commit()
    db.refresh(invitation)
    summary = OrganizationInvitationSummary.model_validate(invitation).model_dump()
    return OrganizationInvitationResponse(**summary, invite_token=token, invite_path=f"/invite/{token}")


@router.post(
    "/{organization_id}/invitations/{invitation_id}/cancel",
    response_model=OrganizationInvitationSummary,
    dependencies=[Depends(require_role("admin", "organization_admin"))],
)
def cancel_invitation(
    organization_id: int,
    invitation_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OrganizationInvitation:
    """Cancel an invitation that has not been used: its link stops working."""
    _require_own_organization(current_user, organization_id, "manage invitations for")
    invitation = (
        db.query(OrganizationInvitation)
        .filter(OrganizationInvitation.organization_id == organization_id,
                OrganizationInvitation.invitation_id == invitation_id)
        .first()
    )
    if invitation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    if invitation.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail=f"This invitation is {invitation.status} and cannot be cancelled.")
    invitation.status = "cancelled"
    record(db, INVITATION_CANCELLED, actor=current_user, target_type="invitation", target_id=invitation_id,
           request=request)
    db.commit()
    db.refresh(invitation)
    return invitation


@router.get(
    "/{organization_id}/invitations",
    response_model=list[OrganizationInvitationSummary],
    dependencies=[Depends(require_role("admin", "organization_admin"))],
)
def list_invitations(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[OrganizationInvitation]:
    _require_own_organization(current_user, organization_id, "view invitations for")

    return (
        db.query(OrganizationInvitation)
        .filter(OrganizationInvitation.organization_id == organization_id)
        .order_by(OrganizationInvitation.created_at.desc())
        .all()
    )


@router.get(
    "/{organization_id}/members",
    response_model=list[OrganizationMembershipResponse],
    dependencies=[Depends(require_role("admin", "organization_admin"))],
)
def list_members(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[OrganizationMembership]:
    _require_own_organization(current_user, organization_id, "view members of")

    return (
        db.query(OrganizationMembership)
        .filter(OrganizationMembership.organization_id == organization_id)
        .order_by(OrganizationMembership.created_at.asc())
        .all()
    )
