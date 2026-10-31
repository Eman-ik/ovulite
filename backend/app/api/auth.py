"""Authentication API endpoints — login, register, seed, me."""

import logging
import os
import secrets
from datetime import datetime, timezone

from fastapi import Request, APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, oauth2_scheme
from app.auth.security import (
    ENVIRONMENT,
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
    verify_token,
)
from app.database import get_db
from app.models.token_blacklist import RevokedToken
from app.database import SessionLocal
from app.models.audit_event import (
    AUTH_LOGIN_FAILURE,
    AUTH_LOGIN_SUCCESS,
    AUTH_LOGOUT,
    OUTCOME_DENIED,
    OUTCOME_FAILURE,
)
from app.models.user import User
from app.services.audit import record, record_auth
from app.models.organization import Organization, OrganizationMembership
from app.schemas.organization import OrganizationRegistrationRequest, OrganizationRegistrationResponse
from app.schemas.auth import GoogleAuthRequest, TokenResponse, RefreshTokenRequest
from app.schemas.user import UserCreate, UserResponse

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")

logger = logging.getLogger(__name__)

router = APIRouter()


def ensure_default_organization(db: Session) -> Organization:
    """Create the default bootstrap organization if it does not exist."""
    organization = (
        db.query(Organization)
        .filter(func.lower(Organization.slug) == "ovulite-default")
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
    if user is None or not verify_password(form_data.password, user.password_hash):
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
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.active:
        record_auth(
            SessionLocal,
            AUTH_LOGIN_FAILURE,
            actor=user,
            actor_label=login_value,
            outcome=OUTCOME_DENIED,
            message="Account is disabled",
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )

    # Update last_login timestamp
    user.last_login = datetime.now(timezone.utc)
    record(db, AUTH_LOGIN_SUCCESS, actor=user, target_type="user",
           target_id=user.user_id, request=request)
    db.commit()

    access_token = create_access_token(
        data={"sub": user.username, "role": user.role, "org_id": user.organization_id}
    )
    refresh_token = create_refresh_token(
        data={"sub": user.username, "org_id": user.organization_id}
    )
    logger.info("User '%s' logged in successfully", user.username)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        organization_id=user.organization_id,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_access_token(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Exchange a valid refresh token for a new access token.
    
    Accepts refresh_token as JSON body field.
    Returns new access_token and the same refresh_token.
    """
    try:
        # Verify refresh token (must be type="refresh")
        token_payload = verify_token(payload.refresh_token, token_type="refresh")
        username = token_payload.get("sub")
        if not username:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )
        
        # Verify user still exists and is active
        user = db.query(User).filter(func.lower(User.username) == func.lower(username)).first()
        if user is None or not user.active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive",
            )
        
        # Create new access token
        new_access_token = create_access_token(
            data={"sub": user.username, "role": user.role, "org_id": user.organization_id}
        )
        
        logger.info("Refreshed access token for user '%s'", user.username)
        return TokenResponse(
            access_token=new_access_token,
            refresh_token=payload.refresh_token,  # Return same refresh token
            organization_id=user.organization_id,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Token refresh failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not refresh token",
        )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserCreate,
    db: Session = Depends(get_db),
) -> User:
    """Self-service sign-up: a viewer account in the default organization.

    It used to take role and organization_id from the caller, unauthenticated, so anyone could make themselves an
    admin of any organization and read its records. Roles, and users in other organizations, are created by that
    organization's admin through /admin/users.
    """
    if payload.role != "viewer" or payload.organization_id is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sign-up creates a viewer account in the default organization. "
                   "An organization's administrator assigns roles from the Users page.",
        )
    if len(payload.password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters")

    existing = db.query(User).filter(func.lower(User.username) == func.lower(payload.username)).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{payload.username}' already exists",
        )

    organization_id = ensure_default_organization(db).organization_id

    user = User(
        organization_id=organization_id,
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
        full_name=payload.full_name,
        email=payload.email,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    membership = OrganizationMembership(
        organization_id=organization_id,
        user_id=user.user_id,
        role=payload.role,
        status="active",
        is_primary=False,
    )
    db.add(membership)
    db.commit()

    logger.info("User '%s' registered with role '%s'", user.username, user.role)
    return user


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
    """Revoke the caller's current access token immediately, rather than waiting for it to expire."""
    payload = verify_token(token)
    jti = payload.get("jti")
    if jti and not db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        exp_ts = payload.get("exp")
        expires_at = (
            datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else datetime.now(timezone.utc)
        )
        db.add(RevokedToken(jti=jti, expires_at=expires_at, revoked_at=datetime.now(timezone.utc)))
        record(db, AUTH_LOGOUT, actor=current_user, target_type="user",
               target_id=current_user.user_id, request=request)
        db.commit()
    logger.info("User '%s' logged out", current_user.username)
    return None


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


@router.post(
    "/register-organization",
    response_model=OrganizationRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_organization(
    payload: OrganizationRegistrationRequest,
    db: Session = Depends(get_db),
) -> OrganizationRegistrationResponse:
    """Create a new organization and its first admin user."""
    org_exists = (
        db.query(Organization)
        .filter(
            or_(
                func.lower(Organization.name) == func.lower(payload.organization.name),
                func.lower(Organization.slug) == func.lower(payload.organization.slug),
            )
        )
        .first()
    )
    if org_exists:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Organization already exists",
        )

    user_filters = [func.lower(User.username) == func.lower(payload.admin_username)]
    if payload.admin_email:
        user_filters.append(func.lower(User.email) == func.lower(payload.admin_email))
    user_exists = db.query(User).filter(or_(*user_filters)).first()
    if user_exists:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admin username or email already exists",
        )

    organization = Organization(**payload.organization.model_dump())
    db.add(organization)
    db.commit()
    db.refresh(organization)

    user = User(
        organization_id=organization.organization_id,
        username=payload.admin_username,
        password_hash=hash_password(payload.admin_password),
        role="admin",
        full_name=payload.admin_full_name,
        email=payload.admin_email,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    membership = OrganizationMembership(
        organization_id=organization.organization_id,
        user_id=user.user_id,
        role="admin",
        status="active",
        is_primary=True,
    )
    db.add(membership)
    db.commit()

    access_token = create_access_token(
        data={"sub": user.username, "role": user.role, "org_id": user.organization_id}
    )
    refresh_token = create_refresh_token(
        data={"sub": user.username, "org_id": user.organization_id}
    )

    return OrganizationRegistrationResponse(
        organization=organization,
        user_id=user.user_id,
        username=user.username,
        role=user.role or "admin",
        access_token=access_token,
        refresh_token=refresh_token,
    )


def _issue_tokens_for(user: User) -> TokenResponse:
    access_token = create_access_token(
        data={"sub": user.username, "role": user.role, "org_id": user.organization_id}
    )
    refresh_token = create_refresh_token(
        data={"sub": user.username, "org_id": user.organization_id}
    )
    return TokenResponse(
        access_token=access_token, refresh_token=refresh_token, organization_id=user.organization_id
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
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid Google token: {exc}",
        )

    email = claims.get("email")
    if not email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google account has no email")
    if not claims.get("email_verified", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Google email is not verified")

    user = db.query(User).filter(func.lower(User.email) == func.lower(email)).first()
    if user is None:
        organization = ensure_default_organization(db)
        user = User(
            organization_id=organization.organization_id,
            username=email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role="viewer",
            full_name=claims.get("name") or email,
            email=email,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        db.add(OrganizationMembership(
            organization_id=organization.organization_id,
            user_id=user.user_id,
            role="viewer",
            status="active",
            is_primary=False,
        ))
        db.commit()
        logger.info("Provisioned new user '%s' via Google Sign-In", user.username)

    if not user.active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    user.last_login = datetime.now(timezone.utc)
    db.commit()
    logger.info("User '%s' logged in via Google", user.username)
    return _issue_tokens_for(user)


@router.post("/google/mock", response_model=TokenResponse)
def google_login_mock(db: Session = Depends(get_db)) -> TokenResponse:
    """Demo Google Sign-In, used by the frontend only when no real
    GOOGLE_CLIENT_ID/VITE_GOOGLE_CLIENT_ID is configured. Logs into (or
    provisions) a fixed local demo account — no real Google verification
    happens here. Refuses to run when ENVIRONMENT=production so this
    password-less login path can never reach a real deployment.
    """
    if ENVIRONMENT == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Mock Google Sign-In is disabled in production.",
        )

    organization = ensure_default_organization(db)
    user = db.query(User).filter(func.lower(User.username) == "google_demo").first()
    if user is None:
        user = User(
            organization_id=organization.organization_id,
            username="google_demo",
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role="viewer",
            full_name="Google Demo User",
            email="google-demo@ovulite.local",
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        db.add(OrganizationMembership(
            organization_id=organization.organization_id,
            user_id=user.user_id,
            role="viewer",
            status="active",
            is_primary=False,
        ))
        db.commit()

    user.last_login = datetime.now(timezone.utc)
    db.commit()
    logger.info("Demo Google Sign-In used for user '%s'", user.username)
    return _issue_tokens_for(user)

