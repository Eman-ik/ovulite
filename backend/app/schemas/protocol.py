"""Pydantic schemas for Protocol CRUD operations."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict

from app.schemas.rules import Written


class ProtocolBase(BaseModel):
    name: str
    description: Optional[str] = None


class ProtocolCreate(ProtocolBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    name: Written
    # SRS FR4.10, FR4.27 (migration 039): natural heat is a protocol with no hormone steps.
    protocol_type: Literal["Synchronization", "Natural heat"] = "Synchronization"


class ProtocolUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    # Deactivated instead of deleted (FR2.13, migration 026); true brings it back.
    active: Optional[bool] = None
    name: Optional[str] = None
    description: Optional[str] = None
    protocol_type: Optional[Literal["Synchronization", "Natural heat"]] = None


class ProtocolResponse(ProtocolBase):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    # False once deactivated: kept for the records that name it (FR2.13).
    active: bool = True
    protocol_id: int
    protocol_type: str = "Synchronization"  # SRS FR4.10, FR4.27
    created_at: datetime

    model_config = {"from_attributes": True}
