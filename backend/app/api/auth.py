"""Authentication API endpoints — login, register, seed, me."""

import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import Request, APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, is_revoked, oauth2_scheme, require_live_session
from app.auth.password_policy import password_problem
from app.auth.security import (
    ENVIRONMENT,
    REFRESH_TOKEN_EXPIRE_DAYS,
    create_access_token,
    create_refresh_token,
    hash_password,
    password_fingerprint,
    verify_password,
    verify_token,
)
from app.database import get_db
from app.models.token_blacklist import RevokedToken
from app.database import SessionLocal
from app.models.audit_event import (
    AUTH_ACCOUNT_LOCKED,
    AUTH_LOGIN_FAILURE,
    AUTH_LOGIN_SUCCESS,
    AUTH_LOGOUT,
    AUTH_PASSWORD_CHANGED,
    OUTCOME_DENIED,
    OUTCOME_FAILURE,
)
from app.models.user import User
from app.services.audit import record, record_auth
from app.models.organization import Organization, OrganizationMembership
from app.schemas.auth import GoogleAuthRequest, PasswordChange, TokenResponse, RefreshTokenRequest
from app.schemas.user import UserCreate, UserResponse

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")

logger = logging.getLogger(__name__)

router = APIRouter()


# The organization: created at bootstrap, it holds the programme's records. OVULITE runs as this one organization;
# no other may be created (see register_organization).
DEFAULT_ORGANIZATION_SLUG = "ovulite-default"


def ensure_default_organization(db: Session) -> Organization:
    """Create the default bootstrap organization if it does not exist."""
    organization = (
        db.query(Organization)
        .filter(func.lower(Organization.slug) == DEFAULT_ORGANIZATION_SLUG)
        .first()
    )
    if organization:
        return organization

    organization = Organization(
        name="Ovulite Default Organization",
        slug="ovulite-default",
        organization_type="lab",
        country="PK",
        time_zone="Asia/Karachi",
        primary_species="Cattle",
    )
    db.add(organization)
    db.commit()
    db.refresh(organization)
    logger.info("Default organization seeded")
    return organization


# The documented development login. A production database never gets it: there the first admin's password must come
# from OVULITE_INITIAL_ADMIN_PASSWORD, or a fresh deployment would open with a password published in the repository.
_DEV_ADMIN_PASSWORD = "ovulite2026"
_MIN_INITIAL_ADMIN_PASSWORD = 12


def _initial_admin_password() -> str | None:
    """The first admin's password, or None in production when none safe is configured."""
    configured = os.getenv("OVULITE_INITIAL_ADMIN_PASSWORD")
    if ENVIRONMENT != "production":
        return configured or _DEV_ADMIN_PASSWORD
    if not configured or len(configured) < _MIN_INITIAL_ADMIN_PASSWORD or configured == _DEV_ADMIN_PASSWORD:
        return None
    return configured


def ensure_default_admin(db: Session) -> bool:
    """Create the default admin user if the database is empty.

    Returns True when a new admin user was created, False otherwise.
    """
    user_count = db.query(User).count()
    if user_count > 0:
        return False

    password = _initial_admin_password()
    if password is None:
        logger.warning(
            "No users exist and OVULITE_INITIAL_ADMIN_PASSWORD is unset, shorter than %d characters, or the "
            "development password; not creating an admin in production.",
            _MIN_INITIAL_ADMIN_PASSWORD,
        )
        return False

    organization = ensure_default_organization(db)

    admin = User(
        organization_id=organization.organization_id,
        username="admin",
        password_hash=hash_password(password),
        role="admin",
        full_name="System Administrator",
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)

    membership = OrganizationMembership(
        organization_id=organization.organization_id,
        user_id=admin.user_id,
        role="admin",
        status="active",
        is_primary=True,
    )
    db.add(membership)
    db.commit()

    logger.info("Default admin user seeded")
    return True


# SRS FR1.6: five consecutive failed sign-ins lock the account; BR1.6: it unlocks after a configurable period
# (default 15 minutes) or when an administrator unlocks it (POST /admin/users/{id}/unlock).
LOCKOUT_ATTEMPTS = 5
LOCKED_MESSAGE = ("This account is locked after repeated failed sign-ins. Try again later, "
                  "or ask an administrator to unlock it.")


def lockout_minutes() -> int:
    """OVULITE_LOCKOUT_MINUTES, 15 by default; a value that is not a whole number of minutes keeps the default."""
    try:
        return max(1, int(os.getenv("OVULITE_LOCKOUT_MINUTES", "15")))
    except ValueError:
        return 15


@router.post("/login", response_model=TokenResponse)
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate a user and return a JWT access token.

    Accepts OAuth2-compatible form data (username + password fields).
    """
    login_value = form_data.username.strip()
    user = (
        db.query(User)
        .filter(
            or_(
                func.lower(User.username) == func.lower(login_value),
                func.lower(User.email) == func.lower(login_value),
            )
        )
        .first()
    )
    now = datetime.now(timezone.utc)
    # A locked account is refused before its password is checked, so a lock reveals nothing about the password.
    # An unknown username is never "locked": it gets the same 401 as a wrong password.
    if user is not None and user.locked_at(now):
        record_auth(SessionLocal, AUTH_LOGIN_FAILURE, actor=user, actor_label=login_value, outcome=OUTCOME_DENIED,
                    message="Account locked", request=request)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=LOCKED_MESSAGE)

    if user is None or not verify_password(form_data.password, user.password_hash):
        locked_now = False
        if user is not None:
            user.failed_login_count = (user.failed_login_count or 0) + 1
            if user.failed_login_count >= LOCKOUT_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=lockout_minutes())
                user.failed_login_count = 0  # the next count starts after the lock
                locked_now = True
            db.commit()
        # Recorded on its own session: a failed login has no successful
        # transaction to ride along with, and it is the event most worth
        # keeping. The attempted identifier is kept; the password never is.
        record_auth(
            SessionLocal,
            AUTH_LOGIN_FAILURE,
            actor=user,
            actor_label=login_value,
            outcome=OUTCOME_FAILURE,
            message="Unknown user" if user is None else "Bad password",
            request=request,
        )
        if locked_now:
            record_auth(SessionLocal, AUTH_ACCOUNT_LOCKED, actor=user, actor_label=login_value,
                        outcome=OUTCOME_DENIED, request=request,
                        message=f"Locked for {lockout_minutes()} minutes after {LOCKOUT_ATTEMPTS} failed sign-ins")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.active:
        reason = _inactive_reason(user)
        record_auth(
            SessionLocal,
            AUTH_LOGIN_FAILURE,
            actor=user,
            actor_label=login_value,
            outcome=OUTCOME_DENIED,
            message=reason,
            request=request,
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=reason)

    # Update last_login timestamp; a successful sign-in ends the run of failures.
    user.last_login = now
    user.failed_login_count = 0
    user.locked_until = None
    record(db, AUTH_LOGIN_SUCCESS, actor=user, target_type="user",
           target_id=user.user_id, request=request)
    db.commit()

    logger.info("User '%s' logged in successfully", user.username)
    return _issue_tokens_for(user)


def _issue_tokens_for(user: User, sid: str | None = None) -> TokenResponse:
    """Access and refresh tokens for one login session (`sid`), bound to the user's current password (`pwv`)."""
    claims = {
        "sub": user.username,
        "org_id": user.organization_id,
        "sid": sid or str(uuid.uuid4()),
        "pwv": password_fingerprint(user.password_hash),
    }
    return TokenResponse(
        access_token=create_access_token(data={**claims, "role": user.role}),
        refresh_token=create_refresh_token(data=claims),
        organization_id=user.organization_id,
        must_change_password=bool(user.must_change_password),
    )


def _revocation(key: str, expires_ts: int | None = None) -> RevokedToken:
    """A revocation row for a token id or a session id. A session id stays revoked as long as its refresh tokens live."""
    now = datetime.now(timezone.utc)
    expires_at = (datetime.fromtimestamp(expires_ts, tz=timezone.utc) if expires_ts
                  else now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS))
    return RevokedToken(jti=key, expires_at=expires_at, revoked_at=now)


def _revoke(db: Session, key: str | None, expires_ts: int | None = None) -> None:
    """Revoke a token or session id, unless it already is."""
    if key and db.get(RevokedToken, key) is None:
        db.add(_revocation(key, expires_ts))


# A refresh token is spent when it is used: it is revoked and a new one is issued in the same session. A spent token
# presented again is a replayed copy, so the whole session is ended, unless it arrives within a few seconds of being
# spent, which is two browser tabs refreshing at once rather than theft; that request is only refused.
_REFRESH_REUSE_GRACE = timedelta(seconds=30)


@router.post("/refresh", response_model=TokenResponse)
def refresh_access_token(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Exchange a refresh token for a new access token and a new refresh token; the one sent is spent.

    Refused (401) when the session was logged out, the password has changed since it began, the account is
    inactive, or the token was already spent.
    """
    refused = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not refresh token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    token_payload = verify_token(payload.refresh_token, token_type="refresh")
    jti, sid = token_payload.get("jti"), token_payload.get("sid")
    username = token_payload.get("sub") or ""
    user = db.query(User).filter(func.lower(User.username) == func.lower(username)).first()
    if user is None or not user.active or not jti:
        raise refused
    require_live_session(token_payload, user)
    if is_revoked(db, sid):
        raise refused

    spent = db.get(RevokedToken, jti)
    if spent is not None:
        spent_at = spent.revoked_at if spent.revoked_at.tzinfo else spent.revoked_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - spent_at > _REFRESH_REUSE_GRACE:
            _revoke(db, sid)
            db.commit()
            logger.warning("A spent refresh token was replayed for user '%s'; its session was ended", user.username)
        raise refused

    # Spend it with a plain insert: the primary key lets exactly one of several simultaneous requests through.
    # (Checking first and inserting only if absent would let a request that lost the race succeed quietly.)
    db.add(_revocation(jti, token_payload.get("exp")))
    try:
        db.commit()
    except IntegrityError:  # another request spent the same token at the same moment
        db.rollback()
        raise refused

    logger.info("Refreshed tokens for user '%s'", user.username)
    return _issue_tokens_for(user, sid=sid)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserCreate,
    db: Session = Depends(get_db),
) -> User:
    """Self-service sign-up: a request for a viewer account in the default organization, pending approval.

    It used to take role and organization_id from the caller, unauthenticated, so anyone could make themselves an
    admin of any organization and read its records. Then it made an active viewer in the organization that holds the
    real records. Now the account can do nothing until an administrator approves it (/admin/users/{id}/approve), as
    the owner decided on 2026-11-01. Roles, and users in other organizations, are assigned by admins.
    """
    if payload.role != "viewer" or payload.organization_id is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sign-up creates a viewer account in the default organization. "
                   "An organization's administrator assigns roles from the Users page.",
        )
    problem = password_problem(payload.password)  # SRS FR1.9: 10 characters, not a common password
    if problem:
        raise HTTPException(status_code=422, detail=problem)

    existing = db.query(User).filter(func.lower(User.username) == func.lower(payload.username)).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{payload.username}' already exists",
        )

    user = _pending_sign_up(db, username=payload.username, password_hash=hash_password(payload.password),
                            full_name=payload.full_name, email=payload.email)
    logger.info("User '%s' signed up and awaits approval", user.username)
    return user


def _pending_sign_up(db: Session, *, username: str, password_hash: str, full_name: str | None,
                     email: str | None) -> User:
    """A viewer in the default organization that can neither log in nor read anything until an admin approves it."""
    organization = ensure_default_organization(db)
    user = User(organization_id=organization.organization_id, username=username, password_hash=password_hash,
                role="viewer", full_name=full_name, email=email, active=False)
    db.add(user)
    db.flush()
    db.add(OrganizationMembership(organization_id=organization.organization_id, user_id=user.user_id, role="viewer",
                                  status="pending", is_primary=False))
    db.commit()
    db.refresh(user)
    return user


def _inactive_reason(user: User) -> str:
    """Why an inactive account cannot log in. Only said after the right password, so it reveals nothing to others."""
    return {
        "pending": "Your account is waiting for an administrator's approval.",
        "rejected": "Your sign-up was not approved. Contact your organization's administrator.",
    }.get(user.approval_status, "Account is disabled")


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    """Return the currently authenticated user's profile."""
    return current_user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """End this login session: the access token, and every refresh token issued in the same session.

    Logout used to revoke only the access token, so the 7-day refresh token kept minting new access tokens.
    Revoking the session id (`sid`) ends both. Other sessions of the same user (another device) stay open.
    """
    payload = verify_token(token)
    _revoke(db, payload.get("jti"), expires_ts=payload.get("exp"))
    _revoke(db, payload.get("sid"))
    record(db, AUTH_LOGOUT, actor=current_user, target_type="user",
           target_id=current_user.user_id, request=request)
    db.commit()
    logger.info("User '%s' logged out", current_user.username)
    return None


@router.post("/change-password", response_model=TokenResponse)
def change_password(
    payload: PasswordChange,
    request: Request,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """A signed-in user sets a new password (SRS FR1.21), also the way out of a forced change (FR1.10).

    Every other session ends, because its tokens carry the old password's fingerprint; this one is revoked too, and
    the answer is a fresh pair of tokens, so the user stays signed in here.
    """
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The current password is not correct.")
    problem = password_problem(payload.new_password)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    if verify_password(payload.new_password, current_user.password_hash):
        raise HTTPException(status_code=422, detail="Choose a password different from the current one.")

    current_user.password_hash = hash_password(payload.new_password)
    current_user.must_change_password = False
    claims = verify_token(token)
    _revoke(db, claims.get("sid"))
    record(db, AUTH_PASSWORD_CHANGED, actor=current_user, target_type="user",
           target_id=current_user.user_id, request=request)
    db.commit()
    logger.info("User '%s' changed their password", current_user.username)
    return _issue_tokens_for(current_user)


@router.post("/seed", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def seed_admin(db: Session = Depends(get_db)) -> User:
    """Create the default admin user if no users exist.

    This is a one-time bootstrap endpoint. Returns 409 if any user
    already exists in the database. Unauthenticated, so it is refused in production, where startup creates the first
    admin from OVULITE_INITIAL_ADMIN_PASSWORD.
    """
    if ENVIRONMENT == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bootstrap seeding is disabled in production; set OVULITE_INITIAL_ADMIN_PASSWORD instead.",
        )
    if not ensure_default_admin(db):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Users already exist. Seed is only for initial bootstrap.",
        )

    return db.query(User).filter(func.lower(User.username) == "admin").first()


@router.post("/register-organization", status_code=status.HTTP_410_GONE)
def register_organization() -> None:
    """Retired: OVULITE runs as one organization, and no other may be created (owner decision, 2026-11-01).

    This endpoint once let anyone create an organization and become its admin; later only the main organization's
    admins could. Now it refuses everyone. The organization_id columns and the tenancy checks stay as a safety net.
    """
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="OVULITE runs as a single organization; new organizations cannot be created.",
    )


@router.post("/google", response_model=TokenResponse)
def google_login(
    payload: GoogleAuthRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate via Google Sign-In.

    Verifies the ID token issued by Google Identity Services against
    GOOGLE_CLIENT_ID, then logs in the matching user (by verified email) or
    provisions a new "viewer" account in the default organization — an
    admin can promote the role afterward. Requires GOOGLE_CLIENT_ID to be
    configured; see .env.example for setup instructions.
    """
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In is not configured on this server (GOOGLE_CLIENT_ID is unset).",
        )

    try:
        claims = google_id_token.verify_oauth2_token(
            payload.token, google_requests.Request(), GOOGLE_CLIENT_ID
        )
    except ValueError as exc:
        logger.info("Google token refused: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google token",
        )

    email = claims.get("email")
    if not email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google account has no email")
    if not claims.get("email_verified", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Google email is not verified")

    user = db.query(User).filter(func.lower(User.email) == func.lower(email)).first()
    if user is None:
        # A first Google sign-in is a sign-up like any other: it waits for an administrator's approval.
        user = _pending_sign_up(db, username=email, password_hash=hash_password(secrets.token_urlsafe(32)),
                                full_name=claims.get("name") or email, email=email)
        logger.info("Provisioned new user '%s' via Google Sign-In; awaits approval", user.username)

    if not user.active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=_inactive_reason(user))

    user.last_login = datetime.now(timezone.utc)
    db.commit()
    logger.info("User '%s' logged in via Google", user.username)
    return _issue_tokens_for(user)


def _demo_google_enabled() -> bool:
    """FR1.23: the password-less demo login is off unless explicitly enabled, and never works in production."""
    return ENVIRONMENT != "production" and os.getenv("OVULITE_ENABLE_DEMO_GOOGLE", "").strip().lower() == "true"


@router.post("/google/mock", response_model=TokenResponse)
def google_login_mock(db: Session = Depends(get_db)) -> TokenResponse:
    """Demo Google Sign-In, for exercising the Google sign-up path in development without a Google account.

    Logs into (or provisions) a fixed local demo account; no real Google verification happens here. It has no button
    in the frontend, and is refused unless OVULITE_ENABLE_DEMO_GOOGLE=true outside production.
    """
    if not _demo_google_enabled():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demonstration sign-in is disabled.",
        )

    user = db.query(User).filter(func.lower(User.username) == "google_demo").first()
    if user is None:
        # The demo account is a sign-up too: it waits for approval, like every other new account.
        user = _pending_sign_up(db, username="google_demo", password_hash=hash_password(secrets.token_urlsafe(32)),
                                full_name="Google Demo User", email="google-demo@ovulite.local")
    if not user.active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=_inactive_reason(user))

    user.last_login = datetime.now(timezone.utc)
    db.commit()
    logger.info("Demo Google Sign-In used for user '%s'", user.username)
    return _issue_tokens_for(user)

