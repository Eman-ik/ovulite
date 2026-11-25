"""Organization and membership schemas."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, ConfigDict

from app.schemas.rules import Written


class OrganizationBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    slug: str = Field(..., min_length=2, max_length=120)
    organization_type: Optional[str] = Field(default=None, max_length=80)
    country: Optional[str] = Field(default=None, max_length=80)
    time_zone: Optional[str] = Field(default=None, max_length=80)
    primary_species: Optional[str] = Field(default=None, max_length=80)


class OrganizationResponse(OrganizationBase):
    organization_id: int
    active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class OrganizationMembershipResponse(BaseModel):
    membership_id: int
    organization_id: int
    user_id: int
    role: str
    status: str
    is_primary: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class OrganizationInvitationCreate(BaseModel):
    """An administrator invites a member of staff (FR1.19). The server sets the expiry: 7 days (SRS Appendix F)."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    email: EmailStr
    role: Written
    notes: Optional[str] = Field(default=None, max_length=500)


class OrganizationInvitationSummary(BaseModel):
    """An invitation as listed: everything but its token, which is shown once, when the invitation is created."""

    invitation_id: int
    organization_id: int
    email: EmailStr
    role: str
    invited_by_user_id: int
    status: str
    expires_at: datetime
    accepted_at: Optional[datetime] = None
    notes: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class OrganizationInvitationResponse(OrganizationInvitationSummary):
    """Answer to creating an invitation: the only time its token is shown. Only its digest is stored."""

    invite_token: str
    invite_path: str
