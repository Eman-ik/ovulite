"""Pydantic schemas for Protocol CRUD operations."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class ProtocolBase(BaseModel):
    name: str
    description: Optional[str] = None


class ProtocolCreate(ProtocolBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)


class ProtocolUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    # Deactivated instead of deleted (FR2.13, migration 026); true brings it back.
    active: Optional[bool] = None
    name: Optional[str] = None
    description: Optional[str] = None


class ProtocolResponse(ProtocolBase):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    # False once deactivated: kept for the records that name it (FR2.13).
    active: bool = True
    protocol_id: int
    created_at: datetime

    model_config = {"from_attributes": True}
