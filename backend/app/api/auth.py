"""Authentication API endpoints — login, register, seed, me."""

import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import Body, Request, Response, APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, is_revoked, oauth2_scheme, require_live_session, require_role
from app.auth.password_policy import password_problem
from app.auth.security import invitation_token_digest
from app.auth.security import (
    ENVIRONMENT,
    REFRESH_TOKEN_EXPIRE_DAYS,
    access_token_lifetime,
    create_access_token,
    create_refresh_token,
    hash_password,
    idle_timeout_minutes,
    password_fingerprint,
    refresh_token_lifetime,
    session_age_limit,
    verify_password,
    verify_token,
)
from app.auth.signup import SIGNUP_CLOSED, VIEWER_SIGN_IN_CLOSED, signup_open
from app.auth.throttle import note_attempt, refuse_if_throttled
from app.database import get_db
from app.models.token_blacklist import RevokedToken
from app.database import SessionLocal
from app.models.audit_event import (
    AUTH_ACCOUNT_LOCKED,
    AUTH_LOGIN_FAILURE,
    AUTH_LOGIN_SUCCESS,
    AUTH_LOGOUT,
    AUTH_PASSWORD_CHANGED,
    AUTH_SIGNUP_REQUESTED,
    AUTH_TOKEN_REFRESH,
    INVITATION_ACCEPTED,
    OUTCOME_DENIED,
    OUTCOME_FAILURE,
)
from app.models.user import User
from app.services import account_links, mailer
from app.services.audit import record, record_auth
from app.services.user_email import TAKEN, refuse_if_taken
from app.models.organization import Organization, OrganizationInvitation, OrganizationMembership
from app.schemas.auth import (
    GoogleAuthRequest,
    InvitationAccept,
    InvitationPreview,
    PasswordChange,
    RefreshTokenRequest,
    TokenResponse,
)
from app.schemas.user import ConfirmEmail, ForgotPassword, GoogleSignUp, ResetPassword, UserCreate, UserResponse, ViewAs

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
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate a user and return a JWT access token; the refresh token goes into an HttpOnly cookie.

    Accepts OAuth2-compatible form data (username + password fields). Refused with 429 when this address or this
    username has had too many failed sign-ins in the last minute (FR1.22), before the password is checked.
    """
    login_value = form_data.username.strip()
    refuse_if_throttled(request, "sign-in", login_value)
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
        note_attempt(request, "sign-in", login_value)
        record_auth(SessionLocal, AUTH_LOGIN_FAILURE, actor=user, actor_label=login_value, outcome=OUTCOME_DENIED,
                    message="Account locked", request=request)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=LOCKED_MESSAGE)

    if user is None or not verify_password(form_data.password, user.password_hash):
        note_attempt(request, "sign-in", login_value)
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

    closed = user.role == "viewer" and not signup_open()  # said only after the right password, so it reveals nothing (DEC-150)
    if closed or not user.active:
        reason = VIEWER_SIGN_IN_CLOSED if closed else _inactive_reason(user)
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
    return _deliver(request, response, _issue_tokens_for(user), include_refresh=_asks_for_refresh_in_body(request))


def _issue_tokens_for(user: User, sid: str | None = None, auth_time: int | None = None) -> TokenResponse:
    """Access and refresh tokens for one login session (`sid`), bound to the user's current password (`pwv`).

    `auth_time` is when the session began; it is carried through every refresh, so no session outlives
    REFRESH_TOKEN_EXPIRE_DAYS however active it is.
    """
    claims = {
        "sub": user.username,
        "org_id": user.organization_id,
        "sid": sid or str(uuid.uuid4()),
        "pwv": password_fingerprint(user.password_hash),
        "auth_time": auth_time or int(datetime.now(timezone.utc).timestamp()),
    }
    return TokenResponse(
        access_token=create_access_token(data={**claims, "role": user.role}),
        refresh_token=create_refresh_token(data=claims),
        expires_in=int(access_token_lifetime().total_seconds()),
        idle_timeout_minutes=idle_timeout_minutes(),
        organization_id=user.organization_id,
        must_change_password=bool(user.must_change_password),
    )


# SEC-16, PLAN step 2.5: the refresh token lives in an HttpOnly cookie, which page scripts cannot read, sent only to
# /auth, only to this site (SameSite=Strict) and, in production, only over HTTPS. It used to sit in localStorage, where
# any script injected into the page could take it and act as the user for a week.
REFRESH_COOKIE = "ovulite_refresh"
REFRESH_COOKIE_PATH = "/auth"
# A client that handles tokens itself (a script, a test) asks for the refresh token in the body with this header.
REFRESH_IN_BODY_HEADER = "x-ovulite-refresh-token"
# Requests that use the cookie must carry this header. Another site cannot add a custom header to a request without
# this server's permission (CORS), so a page elsewhere cannot make the browser renew or end a session.
CSRF_HEADER = "x-ovulite-request"


def _asks_for_refresh_in_body(request: Request) -> bool:
    return request.headers.get(REFRESH_IN_BODY_HEADER, "").strip().lower() == "body"


def _deliver(request: Request, response: Response, tokens: TokenResponse, *, include_refresh: bool) -> TokenResponse:
    """Put the refresh token in its cookie, and in the body only when `include_refresh`."""
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh_token or "",
        max_age=int(refresh_token_lifetime().total_seconds()),
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=ENVIRONMENT == "production",
    )
    if not include_refresh:
        tokens.refresh_token = None
    return tokens


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH, httponly=True, samesite="strict",
                           secure=ENVIRONMENT == "production")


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
    request: Request,
    response: Response,
    payload: RefreshTokenRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Exchange a refresh token for a new access token and a new refresh token; the one sent is spent.

    The browser sends its refresh token in the HttpOnly cookie, with the X-Ovulite-Request header; a script or a test
    may send it in the body instead. Refused (401) when the session was logged out, has been inactive longer than the
    idle period (the token has expired), is older than REFRESH_TOKEN_EXPIRE_DAYS, the password has changed since it
    began, the account is inactive, or the token was already spent. Refused refreshes count against this address
    (FR1.22).
    """
    refuse_if_throttled(request, "refresh")
    refused = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not refresh token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    body_token = payload.refresh_token if payload else None
    cookie_token = None if body_token else request.cookies.get(REFRESH_COOKIE)
    if cookie_token and not request.headers.get(CSRF_HEADER):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This request must come from the Ovulite app.")
    try:
        if not (body_token or cookie_token):
            raise refused
        token_payload = verify_token(body_token or cookie_token, token_type="refresh")
        jti, sid = token_payload.get("jti"), token_payload.get("sid")
        username = token_payload.get("sub") or ""
        user = db.query(User).filter(func.lower(User.username) == func.lower(username)).first()
        if user is None or not user.active or not jti or (user.role == "viewer" and not signup_open()):
            raise refused
        require_live_session(token_payload, user)
        if is_revoked(db, sid):
            raise refused
        auth_time = token_payload.get("auth_time")
        # Tokens from before PLAN step 2.5 carry no auth_time: their sessions end, and everyone signs in once more.
        if not isinstance(auth_time, int) or (
            datetime.now(timezone.utc) - datetime.fromtimestamp(auth_time, tz=timezone.utc) > session_age_limit()
        ):
            raise refused
    except HTTPException:
        # Only a token that was presented and refused counts: a visitor who is not signed in has no cookie, and their
        # page loads must not throttle colleagues signed in from the same address.
        if body_token or cookie_token:
            note_attempt(request, "refresh")
        raise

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
    # SRS FR10.3 (Phase 4f): kept with the spending, so a refused refresh leaves no row.
    record(db, AUTH_TOKEN_REFRESH, actor=user, target_type="user", target_id=user.user_id, request=request)
    try:
        db.commit()
    except IntegrityError:  # another request spent the same token at the same moment
        db.rollback()
        raise refused

    logger.info("Refreshed tokens for user '%s'", user.username)
    # Answering the cookie, the new refresh token goes back only into the cookie: a script in the page that called
    # this endpoint must not receive it.
    return _deliver(request, response, _issue_tokens_for(user, sid=sid, auth_time=auth_time),
                    include_refresh=body_token is not None)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    """Self-service sign-up: a request for a viewer account in the default organization, pending approval.

    It used to take role and organization_id from the caller, unauthenticated, so anyone could make themselves an
    admin of any organization and read its records. Then it made an active viewer in the organization that holds the
    real records. Now the account can do nothing until an administrator approves it (/admin/users/{id}/approve), as
    the owner decided on 2026-11-01. Roles, and users in other organizations, are assigned by admins.
    """
    # Every sign-up counts against this address (FR1.22): each one creates an account request for an administrator.
    refuse_if_throttled(request, "sign-up")
    note_attempt(request, "sign-up")
    if not signup_open():  # a visitor needs no account (DEC-150)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=SIGNUP_CLOSED)
    if payload.role != "viewer" or payload.organization_id is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sign-up creates a viewer account in the default organization. "
                   "An organization's administrator assigns roles from the Users page.",
        )
    problem = password_problem(payload.password)  # SRS FR1.9: 10 characters, not a common password
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    # BR1.12 (migration 030): a request without a reason is refused; the approval queue shows it.
    reason = (payload.signup_reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(status_code=422, detail="Say why you are signing up: the administrator reads it before "
                                                    "approving the request (FR1.12).")

    existing = db.query(User).filter(func.lower(User.username) == func.lower(payload.username)).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{payload.username}' already exists",
        )

    refuse_if_taken(db, payload.email)  # SRS FR1.11
    user = _pending_sign_up(db, username=payload.username, password_hash=hash_password(payload.password),
                            full_name=payload.full_name, email=payload.email)
    user.phone = (payload.phone or "").strip() or None
    user.business_name = (payload.business_name or "").strip() or None
    user.signup_reason = reason
    db.flush()
    record(db, AUTH_SIGNUP_REQUESTED, actor_label=user.username, organization_id=user.organization_id,
           target_type="user", target_id=user.user_id, request=request)  # SRS FR10.3
    db.commit()
    if mailer.configured() and user.email:
        # SRS FR1.24: the request reaches the approval queue once its address is confirmed.
        try:
            with db.begin_nested():
                for membership in user.memberships:
                    membership.status = "unverified"
                account_links.send(db, user, account_links.CONFIRM)
        except mailer.NotSent:
            logger.error("A sign-up's confirmation could not be sent; the request waits for an administrator unconfirmed")
        db.commit()
    db.refresh(user)
    logger.info("User '%s' signed up and awaits approval", user.username)
    return user


@router.post("/confirm-email")
def confirm_email(payload: ConfirmEmail, request: Request, db: Session = Depends(get_db)) -> dict:
    """SRS FR1.24: the emailed link confirms a sign-up's address, and the request goes to the approval queue."""
    refuse_if_throttled(request, "link")
    user = account_links.use(db, payload.token, account_links.CONFIRM)
    if user is None:
        note_attempt(request, "link")
        raise HTTPException(status_code=410, detail="This link is not valid, was used already, or has expired.")
    for membership in user.memberships:
        if membership.status == "unverified":
            membership.status = "pending"
    db.commit()
    return {"message": "Your address is confirmed. An administrator will read your request."}


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(payload: ForgotPassword, request: Request, db: Session = Depends(get_db)) -> dict:
    """SRS FR1.10: a single-use link, where an email service is configured. The answer never says whether the account exists."""
    if not mailer.configured():
        raise HTTPException(status_code=404, detail="Password reset by email is not offered here. Ask an administrator.")
    refuse_if_throttled(request, "link")
    note_attempt(request, "link")
    user = db.query(User).filter(func.lower(User.email) == str(payload.email).lower()).first()
    if user is not None and user.active:
        try:
            with db.begin_nested():
                account_links.send(db, user, account_links.RESET)
                record(db, "auth.password_reset_requested", actor_label=user.username, organization_id=user.organization_id,
                       target_type="user", target_id=user.user_id, request=request)
        except mailer.NotSent:
            logger.error("A password-reset link could not be sent")
        db.commit()
    return {"message": "If an account has this address, a link was sent to it. It works once, for 60 minutes."}


@router.post("/reset-password")
def reset_password(payload: ResetPassword, request: Request, db: Session = Depends(get_db)) -> dict:
    """SRS FR1.10: a new password through the emailed link. Every earlier session of the account ends (its tokens carry the old one)."""
    refuse_if_throttled(request, "link")
    problem = password_problem(payload.new_password)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    user = account_links.use(db, payload.token, account_links.RESET)
    if user is None or not user.active:
        note_attempt(request, "link")
        raise HTTPException(status_code=410, detail="This link is not valid, was used already, or has expired.")
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password, user.failed_login_count, user.locked_until = False, 0, None
    record(db, "auth.password_reset", actor_label=user.username, organization_id=user.organization_id, target_type="user",
           target_id=user.user_id, request=request)
    db.commit()
    return {"message": "Your new password is set. Sign in with it."}


@router.post("/view-as")
def view_as_role(payload: ViewAs, request: Request, db: Session = Depends(get_db),
                 current_user: User = Depends(require_role("admin", "organization_admin"))) -> dict:
    """SRS FR1.26: an administrator starts (or, with no role, ends) viewing the application as a role, read-only. Audited."""
    record(db, "auth.view_as", actor=current_user, target_type="user", target_id=current_user.user_id, request=request,
           message=f"Viewing as {payload.role}" if payload.role else "Stopped viewing as another role")
    db.commit()
    return {"viewing_as": payload.role}


def _new_google_account(claims: dict, db: Session) -> str:
    """The verified address of a Google account that has none here."""
    email = claims.get("email")
    if not email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google account has no email")
    if not claims.get("email_verified", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Google email is not verified")
    return email


@router.post("/google/sign-up", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def google_sign_up(payload: GoogleSignUp, request: Request, db: Session = Depends(get_db)) -> User:
    """SRS FR1.23: a Google account's sign-up: its contact and reason, and an administrator's approval, like any other."""
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Google Sign-In is not configured on this server.")
    refuse_if_throttled(request, "sign-up")
    note_attempt(request, "sign-up")
    if not signup_open():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=SIGNUP_CLOSED)
    try:
        claims = google_id_token.verify_oauth2_token(payload.token, google_requests.Request(), GOOGLE_CLIENT_ID)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Google token")
    email = _new_google_account(claims, db)
    refuse_if_taken(db, email)
    user = _pending_sign_up(db, username=email, password_hash=hash_password(secrets.token_urlsafe(32)), full_name=claims.get("name") or email, email=email)
    user.phone, user.business_name, user.signup_reason = payload.phone, payload.business_name, payload.signup_reason
    db.flush()
    record(db, AUTH_SIGNUP_REQUESTED, actor_label=user.username, organization_id=user.organization_id, target_type="user",
           target_id=user.user_id, request=request)
    db.commit()
    db.refresh(user)
    return user


def _pending_sign_up(db: Session, *, username: str, password_hash: str, full_name: str | None,
                     email: str | None) -> User:
    """A viewer in the default organization that can neither log in nor read anything until an admin approves it."""
    if not signup_open():  # a first Google sign-in makes no account either (DEC-150)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=SIGNUP_CLOSED)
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
        "unverified": "Confirm your email address first: we sent you a link.",
        "rejected": "Your sign-up was not approved. Contact your organization's administrator.",
    }.get(user.approval_status, "Account is disabled")


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    """Return the currently authenticated user's profile."""
    return current_user


_optional_bearer = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


def session_user(
    request: Request,
    token: str | None = Depends(_optional_bearer),
    db: Session = Depends(get_db),
) -> tuple[User, dict]:
    """The signed-in user and the claims naming their session, from the access token or, when that has expired (an
    idle sign-out), from the refresh cookie with the X-Ovulite-Request header. 401 without either."""
    if token:
        try:
            return get_current_user(request, token, db), verify_token(token)
        except HTTPException:
            pass
    cookie_token = request.cookies.get(REFRESH_COOKIE)
    if cookie_token and request.headers.get(CSRF_HEADER):
        try:
            claims = verify_token(cookie_token, token_type="refresh")
        except HTTPException:
            claims = None
        user = None if claims is None else (
            db.query(User).filter(func.lower(User.username) == func.lower(claims.get("sub") or "")).first())
        if user is not None:
            return user, claims
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated",
                        headers={"WWW-Authenticate": "Bearer"})


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    session: tuple[User, dict] = Depends(session_user),
    db: Session = Depends(get_db),
) -> Response:
    """End this login session: the access token, every refresh token issued in the same session, and the cookie.

    Logout used to revoke only the access token, so the 7-day refresh token kept minting new access tokens.
    Revoking the session id (`sid`) ends both. Other sessions of the same user (another device) stay open.
    """
    current_user, claims = session
    _revoke(db, claims.get("jti"), expires_ts=claims.get("exp"))
    _revoke(db, claims.get("sid"))
    record(db, AUTH_LOGOUT, actor=current_user, target_type="user",
           target_id=current_user.user_id, request=request)
    db.commit()
    logger.info("User '%s' logged out", current_user.username)
    done = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(done)
    return done


@router.post("/change-password", response_model=TokenResponse)
def change_password(
    payload: PasswordChange,
    request: Request,
    response: Response,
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
    return _deliver(request, response, _issue_tokens_for(current_user),
                    include_refresh=_asks_for_refresh_in_body(request))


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
    request: Request,
    response: Response,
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

    refuse_if_throttled(request, "google")
    try:
        claims = google_id_token.verify_oauth2_token(
            payload.token, google_requests.Request(), GOOGLE_CLIENT_ID
        )
    except ValueError as exc:
        # SEC-15 (Phase 4f): the library's text can quote the token it could not read; only the kind is logged.
        logger.info("Google token refused (%s)", type(exc).__name__)
        note_attempt(request, "google")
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
        if not signup_open():
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=SIGNUP_CLOSED)
        # SRS FR1.23: a Google account's sign-up asks for the contact and the reason, as any sign-up does.
        raise HTTPException(status_code=409, detail={"code": "google_details_required", "email": email, "name": claims.get("name"),
                                                     "message": "Finish signing up: give a phone, a farm or business and why."})

    if user.role == "viewer" and not signup_open():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=VIEWER_SIGN_IN_CLOSED)
    if not user.active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=_inactive_reason(user))

    user.last_login = datetime.now(timezone.utc)
    db.commit()
    logger.info("User '%s' logged in via Google", user.username)
    return _deliver(request, response, _issue_tokens_for(user), include_refresh=_asks_for_refresh_in_body(request))


def _demo_google_enabled() -> bool:
    """FR1.23: the password-less demo login is off unless explicitly enabled, and never works in production."""
    return ENVIRONMENT != "production" and os.getenv("OVULITE_ENABLE_DEMO_GOOGLE", "").strip().lower() == "true"


@router.post("/google/mock", response_model=TokenResponse)
def google_login_mock(request: Request, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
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
    if user.role == "viewer" and not signup_open():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=VIEWER_SIGN_IN_CLOSED)
    if not user.active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=_inactive_reason(user))

    user.last_login = datetime.now(timezone.utc)
    db.commit()
    logger.info("Demo Google Sign-In used for user '%s'", user.username)
    return _deliver(request, response, _issue_tokens_for(user), include_refresh=_asks_for_refresh_in_body(request))


# Invitations (SRS FR1.19, PLAN step 2.5). An administrator invites a member of staff (/organizations/{id}/invitations);
# the link carries a random token that is shown once and stored only as its SHA-256 digest, so a copy of the database
# cannot be used to accept an invitation. These two endpoints need no sign-in: the invited person has no account yet.


def _open_invitation(db: Session, request: Request, token: str) -> OrganizationInvitation:
    """The pending, unexpired invitation this token names. 404 unknown, 410 expired or cancelled, 409 already used."""
    refuse_if_throttled(request, "invitation")
    invitation = (
        db.query(OrganizationInvitation)
        .filter(OrganizationInvitation.token == invitation_token_digest(token))
        .first()
    )
    problem = None
    if invitation is None:
        problem = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This invitation link is not valid.")
    elif invitation.status == "accepted":
        problem = HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This invitation was already used.")
    elif invitation.status == "cancelled":
        problem = HTTPException(status_code=status.HTTP_410_GONE, detail="This invitation was cancelled.")
    else:
        expires = invitation.expires_at
        expires = expires if expires.tzinfo else expires.replace(tzinfo=timezone.utc)
        if invitation.status != "pending" or expires <= datetime.now(timezone.utc):
            problem = HTTPException(status_code=status.HTTP_410_GONE, detail="This invitation has expired.")
    if problem is not None:
        note_attempt(request, "invitation")  # guessing links counts against the address (FR1.22)
        raise problem
    return invitation


@router.get("/invitations/{token}", response_model=InvitationPreview)
def preview_invitation(token: str, request: Request, db: Session = Depends(get_db)) -> InvitationPreview:
    """What the invitation offers: the organization, the email it was sent to and the role."""
    invitation = _open_invitation(db, request, token)
    return InvitationPreview(organization_name=invitation.organization.name, email=invitation.email,
                             role=invitation.role, expires_at=invitation.expires_at)


@router.post("/invitations/{token}/accept", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def accept_invitation(token: str, payload: InvitationAccept, request: Request, db: Session = Depends(get_db)) -> User:
    """Create the invited person's account, active, with the invitation's role and email. The link then stops working."""
    invitation = _open_invitation(db, request, token)
    problem = password_problem(payload.password)  # FR1.9 on every path that sets a password
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    username = payload.username.strip()
    if db.query(User).filter(func.lower(User.username) == func.lower(username)).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Username '{username}' is already taken.")
    if db.query(User).filter(func.lower(User.email) == func.lower(invitation.email)).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=TAKEN + " Ask your administrator.")

    user = User(organization_id=invitation.organization_id, username=username,
                password_hash=hash_password(payload.password), role=invitation.role,
                full_name=(payload.full_name or "").strip() or None, email=invitation.email, active=True)
    db.add(user)
    db.flush()
    db.add(OrganizationMembership(organization_id=invitation.organization_id, user_id=user.user_id,
                                  role=invitation.role, status="active", is_primary=True))
    invitation.status = "accepted"
    invitation.accepted_at = datetime.now(timezone.utc)
    record(db, INVITATION_ACCEPTED, actor=user, target_type="invitation", target_id=invitation.invitation_id,
           request=request, detail={"role": invitation.role})
    db.commit()
    db.refresh(user)
    logger.info("Invitation %s accepted by new user '%s'", invitation.invitation_id, user.username)
    return user

