"""FastAPI dependencies for authentication and role-based access control."""

from typing import Callable

from fastapi import Request, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.auth import view_as
from app.auth.security import password_fingerprint, verify_token
from app.database import get_db
from app.models.organization import Organization
from app.models.token_blacklist import RevokedToken
from app.models.user import User
from app.services.audit import set_audit_actor

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def is_revoked(db: Session, *ids: str | None) -> bool:
    """True when any of these token or session ids has been revoked."""
    ids = [value for value in ids if value]
    return bool(ids) and db.query(RevokedToken.jti).filter(RevokedToken.jti.in_(ids)).first() is not None


def require_live_session(payload: dict, user: User) -> None:
    """Refuse a token whose session was set up under a different password.

    Every token carries its login session (`sid`, revoked as a whole at logout) and a fingerprint of the password
    hash it was issued under (`pwv`). Tokens without them predate session revocation and are refused too.
    """
    if not payload.get("sid") or payload.get("pwv") != password_fingerprint(user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is no longer valid; please log in again",
            headers={"WWW-Authenticate": "Bearer"},
        )


PASSWORD_CHANGE_PATHS = ("/auth/me", "/auth/logout", "/auth/change-password")


def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Extract the current user from the JWT bearer token.

    Validates the token, looks up the user in the database,
    and confirms the account is active.
    """
    payload = verify_token(token)
    username: str | None = payload.get("sub")
    token_org_id = payload.get("org_id")
    if username is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
        )

    if is_revoked(db, payload.get("jti"), payload.get("sid")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    if not user.active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account",
        )
    if token_org_id is not None and user.organization_id != token_org_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token organization mismatch",
        )
    require_live_session(payload, user)
    # After an administrator's reset (SRS FR1.10) the account can only see itself, sign out, or set its new password.
    if user.must_change_password and not request.url.path.endswith(PASSWORD_CHANGE_PATHS):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Set a new password before continuing.",
        )

    # Bind the actor for this request so the session-level audit listener can
    # attribute any write it observes. Done here rather than in middleware
    # because this is the one place the authenticated user is resolved, so a
    # new router cannot forget it.
    set_audit_actor(
        db,
        user_id=user.user_id,
        username=user.username,
        role=user.role,
        organization_id=user.organization_id,
        request=request,
    )
    return view_as.person(user, request, db, ("admin", "organization_admin"))  # FR1.26


def get_current_organization(current_user: User = Depends(get_current_user)) -> Organization:
    """Return the authenticated user's organization."""
    if current_user.organization_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not assigned to an organization",
        )
    organization = current_user.organization
    if organization is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )
    return organization


# The four operational roles, plus the two support roles. `role` is a free
# string column on User, so this tuple is the vocabulary rather than a DB
# constraint — it must stay in sync with CANONICAL_ROLES in
# frontend/src/lib/roleRoutes.ts.
#
# "et team" is the legacy string for veterinarian; the imported ET dataset
# uses it, so both are accepted wherever a vet is allowed.
CANONICAL_ROLES = (
    "admin",
    "organization_admin",
    "embryologist",
    "veterinarian",
    "et team",
    "researcher",
    "viewer",
)

# Write/delete role groups for the core clinical CRUD routers. Reading is limited separately, per router, in
# app/main.py (STAFF_ROLES, LAB_READ_ROLES below). Mutation is split along the lab-side / ET-side line the SRS describes:
# embryologist owns lab data entry, et team/veterinarian own recipient and
# transfer entry. admin and organization_admin can write everywhere.
#
# `researcher` is deliberately absent from both: the role analyses outcomes
# and evaluates models, and must not be able to edit clinical records.
LAB_WRITE_ROLES = ("admin", "organization_admin", "embryologist")
ET_WRITE_ROLES = ("admin", "organization_admin", "et team", "veterinarian")

# admin and organization_admin are the same role (owner decision, 2026-11-01); both names are kept because both are
# stored on existing accounts. Anything an admin may do, an organization_admin may do.
ADMIN_ROLES = ("admin", "organization_admin")

# Analytics and exports, matching what the screens show (frontend/src/lib/roleRoutes.ts): analytics for admins and
# researchers; exports for every role but viewer. The API used to serve both to any logged-in user, including a
# viewer whose screens hid them.
ANALYTICS_ROLES = (*ADMIN_ROLES, "researcher")
EXPORT_ROLES = (*ADMIN_ROLES, "embryologist", "veterinarian", "et team", "researcher")

# Running a prediction is a third thing, and lumping it into ET_WRITE_ROLES
# conflated three different privileges:
#
#   generate a prediction  — asks the model a question about a candidate
#                            transfer. An embryologist deciding whether to
#                            freeze or transfer an embryo has a real use for
#                            it, and it commits nothing clinically.
#   select for a case      — declares which prediction drives this transfer.
#                            A clinical decision, ET-side.
#   record the outcome     — states whether the recipient was pregnant. An
#                            observation only the ET side makes.
#
# So only the first opens to the lab. The other two stay on ET_WRITE_ROLES.
PREDICTION_RUN_ROLES = (
    "admin",
    "organization_admin",
    "et team",
    "veterinarian",
    "embryologist",
)

# Who may see the programme's records at all: every staff role, never a viewer (SEC-17, DEC-21). A viewer is an
# outside prospect and is shown only totals computed for outsiders (FR7.30 to FR7.33).
STAFF_ROLES = (*ADMIN_ROLES, "embryologist", "veterinarian", "et team", "researcher")

# Who may read a record itself: a case, an animal, an embryo, a client, an order, an estimate. Not the researcher, who
# reads analyses only (owner, 25 November, DEC-146): rates, comparisons, the model's test, files without names.
RECORD_ROLES = (*ADMIN_ROLES, "embryologist", "veterinarian", "et team")

# Who may match an embryo to a recipient (SRS access matrix, Module 11): the same people.
MATCH_ROLES = RECORD_ROLES

# Who may see lab work (OPU, maturation, fertilization, culture, the lab board, lab QC): the lab and the administrator.
# Not the veterinarian: lab work belongs to the lab (DEC-82). A veterinarian still lists embryos, through /embryos, to
# choose one for a transfer. Not the researcher (DEC-146).
LAB_READ_ROLES = (*ADMIN_ROLES, "embryologist")

# The OPU (owner, 10 December 2026, DEC-178): the veterinarian performs it at the farm, so the veterinarian and the
# administrator record and correct the session; the laboratory reads it, to take its oocytes on to IVM and IVF.
OPU_WRITE_ROLES = (*ADMIN_ROLES, "veterinarian", "et team")
OPU_READ_ROLES = (*ADMIN_ROLES, "embryologist", "veterinarian", "et team")

_SYNONYMS = {"organization_admin": "admin", "et team": "veterinarian"}


def names_hidden(user: User) -> bool:
    """Whether staff and farm names reach this person as codes only: the researcher's (DEC-146)."""
    return canonical_role(user.role) == "researcher"


def canonical_role(role: str | None) -> str | None:
    """The role a stored role string stands for: organization_admin is admin and "et team" is veterinarian.
    Anything unknown is None, so a caller can refuse it."""
    if not role:
        return None
    value = role.strip().lower()
    return _SYNONYMS.get(value, value) if value in CANONICAL_ROLES else None


def require_role(*allowed_roles: str) -> Callable:
    """Return a dependency that restricts access to users with specific roles.

    Usage:
        @router.get("/admin-only", dependencies=[Depends(require_role("admin"))])
    """

    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' not authorized. Required: {', '.join(allowed_roles)}",
            )
        return current_user

    return role_checker


# SRS FR2.26 (Phase 4b, migration 046): bulk import (the import screen's inspection, preview and commit, its batches
# and their files, and the image-archive upload) is for administrators and the members of staff an administrator makes
# data managers. A researcher reads and writes nothing, and a viewer is not staff, so neither can be one.
DATA_MANAGER_ROLES = ("embryologist", "veterinarian", "et team")


def may_import(user: User) -> bool:
    return user.role in ADMIN_ROLES or (bool(getattr(user, "data_manager", False)) and user.role in DATA_MANAGER_ROLES)


def require_data_manager(current_user: User = Depends(get_current_user)) -> User:
    if not may_import(current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Importing files is for administrators and data managers (SRS FR2.26).")
    return current_user
