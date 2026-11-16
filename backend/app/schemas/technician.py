"""Pydantic schemas for Technician CRUD operations."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class TechnicianBase(BaseModel):
    name: str
    role: Optional[str] = "ET Technician"
    active: bool = True


class TechnicianCreate(TechnicianBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)


class TechnicianUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    name: Optional[str] = None
    role: Optional[str] = None
    active: Optional[bool] = None


class TechnicianResponse(TechnicianBase):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    technician_id: int
    created_at: datetime

    model_config = {"from_attributes": True}
