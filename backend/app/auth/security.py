"""JWT token creation/verification and password hashing utilities."""

import hashlib
import hmac
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt  # PyJWT. It replaces python-jose, which has unfixed CVEs (among them algorithm confusion in verification).
from fastapi import HTTPException, status
from jwt import PyJWTError as JWTError
from passlib.context import CryptContext

logger = logging.getLogger(__name__)

_INSECURE_DEFAULT_SECRET = "change-me-in-production-use-openssl-rand-hex-32"
# Signing keys that appear in this repository (the placeholder, the Jenkinsfile, the CI workflow). Anyone can read
# them, so a production server must never sign tokens with one.
_PUBLISHED_SECRETS = {
    _INSECURE_DEFAULT_SECRET,
    "ovulite-secret-key",
    "test-secret-key-for-ci",
    "test-jwt-secret-for-ci",
}
_MIN_PRODUCTION_SECRET_LENGTH = 32
ENVIRONMENTS = ("development", "test", "production")

# The deployment mode must be stated. It used to default to development, so a deployment that forgot it ran with
# the placeholder signing key, the published admin password and the password-less demo login. Local work states
# ENVIRONMENT=development (backend/.env.example, CLAUDE.md); the test suite sets ENVIRONMENT=test.
ENVIRONMENT = (os.getenv("ENVIRONMENT") or "").strip().lower()
if ENVIRONMENT not in ENVIRONMENTS:
    raise RuntimeError(
        f"ENVIRONMENT must be one of {', '.join(ENVIRONMENTS)} (got {ENVIRONMENT or 'nothing'}). Refusing to start "
        "rather than guess: set ENVIRONMENT=development for local work, ENVIRONMENT=production for a deployment."
    )

_configured_secret = os.getenv("SECRET_KEY")
if ENVIRONMENT == "production":
    if not _configured_secret:
        raise RuntimeError(
            "SECRET_KEY is not set. Per NFR-SEC-05, secrets must come from environment/secrets "
            "management, not source defaults — refusing to start in production without one."
        )
    if _configured_secret in _PUBLISHED_SECRETS:
        raise RuntimeError(
            "SECRET_KEY is a value published in this repository while ENVIRONMENT=production. "
            "Generate a real secret (e.g. `openssl rand -hex 32`) and set it via .env/secrets management."
        )
    if len(_configured_secret) < _MIN_PRODUCTION_SECRET_LENGTH:
        raise RuntimeError(
            f"SECRET_KEY is shorter than {_MIN_PRODUCTION_SECRET_LENGTH} characters while ENVIRONMENT=production. "
            "Generate one with `openssl rand -hex 32`."
        )
elif not _configured_secret:
    logger.warning(
        "SECRET_KEY is not set; using the documented development placeholder. "
        "This is only safe outside production — set a real SECRET_KEY in .env before deploying."
    )
    _configured_secret = _INSECURE_DEFAULT_SECRET

SECRET_KEY = _configured_secret
# Only the HMAC algorithms sign these tokens. The setting used to be passed through as given, so ALGORITHM=none, or the
# name of an asymmetric algorithm, would have changed how every token is checked.
ALLOWED_ALGORITHMS = ("HS256", "HS384", "HS512")
ALGORITHM = (os.getenv("ALGORITHM") or "HS256").strip().upper()
if ALGORITHM not in ALLOWED_ALGORITHMS:
    raise RuntimeError(f"ALGORITHM must be one of {', '.join(ALLOWED_ALGORITHMS)} (got {ALGORITHM or 'nothing'}).")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a plaintext password using argon2."""
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plaintext password against an argon2 hash."""
    return pwd_context.verify(plain, hashed)


def password_fingerprint(password_hash: str) -> str:
    """A short keyed digest of the stored password hash, carried in every token as `pwv`.

    Setting a new password changes the hash, so every token issued before it stops matching and is refused: a
    password reset ends all of that user's sessions without a schema change. Keyed, so the token reveals nothing
    about the hash.
    """
    return hmac.new(SECRET_KEY.encode(), password_hash.encode(), hashlib.sha256).hexdigest()[:16]


def create_access_token(
    data: dict[str, Any],
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token with the given payload and expiry."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire, "type": "access", "jti": str(uuid.uuid4())})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(
    data: dict[str, Any],
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT refresh token with longer expiry."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    )
    to_encode.update({"exp": expire, "type": "refresh", "jti": str(uuid.uuid4())})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def verify_token(token: str, token_type: str = "access") -> dict[str, Any]:
    """Decode and validate a JWT. Raises 401 on any failure."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        # Only this server's algorithm, and a token must carry its expiry and subject (SRS SEC-4).
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
        if payload.get("sub") is None:
            raise credentials_exception
        # Verify token type matches expected
        if payload.get("type") != token_type:
            raise credentials_exception
        return payload
    except JWTError:
        raise credentials_exception

