"""Pydantic schemas for Technician CRUD operations."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.rules import Written


class TechnicianBase(BaseModel):
    name: str
    role: Optional[str] = "ET Technician"
    active: bool = True


class TechnicianCreate(TechnicianBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    name: Written


class TechnicianUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    name: Optional[str] = None
    role: Optional[str] = None
    active: Optional[bool] = None


class SamePerson(BaseModel):
    """SRS FR8.16: the record this one's work is counted with; null takes the link back."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    same_person_as_id: Optional[int] = None
    reason: Optional[str] = Field(None, max_length=300)


class TechnicianResponse(TechnicianBase):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    technician_id: int
    created_at: datetime
    same_person_as_id: Optional[int] = None
    same_person_reason: Optional[str] = None

    model_config = {"from_attributes": True}
