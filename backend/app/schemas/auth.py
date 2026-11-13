"""Authentication request/response schemas."""

from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict


class LoginRequest(BaseModel):
    """Login credentials submitted by the user."""

    username: str
    password: str


class TokenResponse(BaseModel):
    """JWT token returned after successful authentication.

    The refresh token travels in an HttpOnly cookie, out of reach of page scripts (SEC-16). It is in this body only for
    a client that asks for it with the header `X-Ovulite-Refresh-Token: body` (scripts and tests), or that sent its
    refresh token in a body, never in answer to the cookie.
    """

    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int = 1800  # seconds the access token lives
    # The session ends after this many minutes without activity (FR1.7); the browser warns before it does.
    idle_timeout_minutes: int = 30
    organization_id: int | None = None
    # After an administrator's reset the user must set a new password before anything else (SRS FR1.10).
    must_change_password: bool = False


class PasswordChange(BaseModel):
    """A signed-in user changing their own password (SRS FR1.21)."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    current_password: str
    new_password: str


class RefreshTokenRequest(BaseModel):
    """Request body for token refresh, for clients without the cookie. The browser sends no body."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    refresh_token: str | None = None


class InvitationPreview(BaseModel):
    """What an invitation link shows before it is accepted (FR1.19). Never the token or who sent it."""

    organization_name: str
    email: str
    role: str
    expires_at: datetime


class InvitationAccept(BaseModel):
    """The invited person's own details; the role and email come from the invitation."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    username: str = Field(..., min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.@-]+$")
    full_name: str | None = Field(default=None, max_length=200)
    password: str


class GoogleAuthRequest(BaseModel):
    """Request body for Google Sign-In — the ID token from Google Identity Services."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    token: str


