"""Pydantic schemas for Sire CRUD operations."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from app.schemas.animal_status import AnimalStatusFields
from pydantic import BaseModel, ConfigDict


class SireBase(BaseModel):
    name: str
    breed: Optional[str] = None
    birth_weight_epd: Optional[Decimal] = None
    semen_type: Optional[str] = None
    # SRS FR2.12 (migration 045): from the semen suppliers' list.
    semen_supplier: Optional[str] = None
    notes: Optional[str] = None


class SireCreate(SireBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)


class SireUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    # Deactivated instead of deleted (FR2.13, migration 026); true brings it back.
    active: Optional[bool] = None
    name: Optional[str] = None
    breed: Optional[str] = None
    birth_weight_epd: Optional[Decimal] = None
    semen_type: Optional[str] = None
    semen_supplier: Optional[str] = None
    notes: Optional[str] = None


class SireResponse(SireBase, AnimalStatusFields):  # + status, its date and reason (FR2.27)
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    # False once deactivated: kept for the records that name it (FR2.13).
    active: bool = True
    sire_id: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
