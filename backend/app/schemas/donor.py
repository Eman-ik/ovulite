"""Pydantic schemas for Donor CRUD operations."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict


class DonorBase(BaseModel):
    tag_id: str
    breed: Optional[str] = None
    birth_weight_epd: Optional[Decimal] = None
    notes: Optional[str] = None


class DonorCreate(DonorBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)


class DonorUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    tag_id: Optional[str] = None
    breed: Optional[str] = None
    birth_weight_epd: Optional[Decimal] = None
    notes: Optional[str] = None


class DonorResponse(DonorBase):
    donor_id: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
