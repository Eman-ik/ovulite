"""Schemas for administrative user management."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.rules import Written

from app.auth.dependencies import CANONICAL_ROLES
from app.auth.password_policy import password_problem


def _validate_role(value: Optional[str]) -> Optional[str]:
    if value is not None and value not in CANONICAL_ROLES:
        raise ValueError(f"role must be one of {', '.join(CANONICAL_ROLES)}")
    return value


def _validate_password(value: str) -> str:
    problem = password_problem(value)  # SRS FR1.9, the same rule as sign-up
    if problem:
        raise ValueError(problem)
    return value


class AdminUserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    username: Written = Field(min_length=3, max_length=100)
    password: str
    role: str
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    active: bool = True

    _role = field_validator("role")(lambda cls, v: _validate_role(v))
    _password = field_validator("password")(lambda cls, v: _validate_password(v))


class AdminUserUpdate(BaseModel):
    """Password is deliberately absent — it has its own endpoint.

    Bundling a password reset into a general update makes it impossible to audit
    "who changed whose password" separately from "who renamed whom".
    """
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    role: Optional[str] = None
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    active: Optional[bool] = None
    data_manager: Optional[bool] = None  # SRS FR2.26; refused for a viewer

    _role = field_validator("role")(lambda cls, v: _validate_role(v))


class AdminPasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    new_password: str
    _password = field_validator("new_password")(lambda cls, v: _validate_password(v))


class AdminUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    # Sent back as ?version= when saving (SRS REL-8; Phase 4f, migration 048).
    version: int = 1
    username: str
    role: Optional[str] = None
    full_name: Optional[str] = None
    email: Optional[str] = None
    active: bool
    # SRS FR2.26 (migration 046): an administrator lets this member of staff import files.
    data_manager: bool = False
    organization_id: Optional[int] = None
    created_at: Optional[datetime] = None
    last_login: Optional[datetime] = None
    # "pending" or "rejected" for a self sign-up awaiting, or refused, approval; otherwise "approved".
    approval_status: str = "approved"
    # What a prospective client gave at sign-up, for the approval queue (SRS FR1.12, migration 030).
    phone: Optional[str] = None
    business_name: Optional[str] = None
    signup_reason: Optional[str] = None
    # The administrator's note on approving or refusing the sign-up (SRS FR1.18, migration 045).
    approval_note: Optional[str] = None
    # Sign-in lock after repeated failures (SRS FR1.6) and the pending forced password change (FR1.10).
    locked_until: Optional[datetime] = None
    must_change_password: bool = False


class AdminApproval(BaseModel):
    """Approving a sign-up. The account is a viewer unless a role is given here."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    role: Optional[str] = None
    note: Optional[str] = Field(None, max_length=500, description="Why it is approved (SRS FR1.18); optional")
    _role = field_validator("role")(lambda cls, v: _validate_role(v))


class AdminDecision(BaseModel):
    """Refusing a sign-up, optionally with a note (SRS FR1.18)."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    note: Optional[str] = Field(None, max_length=500)


class RoleDescriptor(BaseModel):
    """A role plus what it can actually do, so the picker is not a bare list."""

    role: str
    label: str
    description: str
    can_write_lab: bool
    can_write_et: bool
    can_run_predictions: bool
    is_admin: bool
