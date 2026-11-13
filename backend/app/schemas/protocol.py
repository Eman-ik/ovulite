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
    name: Optional[str] = None
    description: Optional[str] = None


class ProtocolResponse(ProtocolBase):
    protocol_id: int
    created_at: datetime

    model_config = {"from_attributes": True}
