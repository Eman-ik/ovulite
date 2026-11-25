"""User-related Pydantic schemas."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, ConfigDict, Field

from app.schemas.rules import Written


class UserCreate(BaseModel):
    """Schema for creating a new user."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    username: Written
    password: str
    role: str = "viewer"
    organization_id: Optional[int] = None
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    # A prospective client's sign-up (SRS FR1.12, migration 030): the reason is required at sign-up.
    phone: Optional[str] = Field(default=None, max_length=40)
    business_name: Optional[str] = Field(default=None, max_length=200)
    signup_reason: Optional[str] = Field(default=None, max_length=2000)


class UserResponse(BaseModel):
    """Public user data returned by the API (never includes password_hash)."""

    user_id: int
    organization_id: Optional[int] = None
    username: str
    role: Optional[str]
    full_name: Optional[str]
    email: Optional[str]
    active: bool
    created_at: datetime
    # True after an administrator's reset, until the user sets a new password (SRS FR1.10).
    must_change_password: bool = False
    # SRS FR2.26 (migration 046): may import files (administrators always may).
    data_manager: bool = False

    model_config = {"from_attributes": True}


class UserInDB(UserResponse):
    """Internal schema that includes the password hash (never returned to client)."""

    password_hash: str
