"""JWT token creation/verification and password hashing utilities."""

import hashlib
import hmac
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from jose import JWTError, jwt
from passlib.context import CryptContext

logger = logging.getLogger(__name__)

_INSECURE_DEFAULT_SECRET = "change-me-in-production-use-openssl-rand-hex-32"
_configured_secret = os.getenv("SECRET_KEY")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()

if not _configured_secret:
    if ENVIRONMENT == "production":
        raise RuntimeError(
            "SECRET_KEY is not set. Per NFR-SEC-05, secrets must come from environment/secrets "
            "management, not source defaults â€” refusing to start in production without one."
        )
    logger.warning(
        "SECRET_KEY is not set; using the documented development placeholder. "
        "This is only safe outside production â€” set a real SECRET_KEY in .env before deploying."
    )
    _configured_secret = _INSECURE_DEFAULT_SECRET
elif _configured_secret == _INSECURE_DEFAULT_SECRET and ENVIRONMENT == "production":
    raise RuntimeError(
        "SECRET_KEY is still the documented placeholder value while ENVIRONMENT=production. "
        "Generate a real secret (e.g. `openssl rand -hex 32`) and set it via .env/secrets management."
    )

SECRET_KEY = _configured_secret
ALGORITHM = os.getenv("ALGORITHM", "HS256")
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
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("sub") is None:
            raise credentials_exception
        # Verify token type matches expected
        if payload.get("type") != token_type:
            raise credentials_exception
        return payload
    except JWTError:
        raise credentials_exception

