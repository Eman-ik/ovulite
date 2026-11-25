"""Pydantic schemas for Donor CRUD operations."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from app.schemas.animal_status import AnimalStatusFields
from app.schemas.rules import Epd, Written
from pydantic import BaseModel, ConfigDict, Field


class DonorBase(BaseModel):
    tag_id: str
    # SRS FR2.1 (migration 045): the donor's farm, where known; one donor per tag and farm.
    farm_location: Optional[str] = Field(None, max_length=200)
    farm_id: Optional[int] = None  # SRS FR2.33: a farm of the register; sets the farm's name too
    breed: Optional[str] = None
    birth_weight_epd: Optional[Decimal] = None
    notes: Optional[str] = None


class DonorCreate(DonorBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    tag_id: Written
    birth_weight_epd: Optional[Epd] = None


class DonorUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    # Deactivated instead of deleted (FR2.13, migration 026); true brings it back.
    active: Optional[bool] = None
    tag_id: Optional[str] = None
    farm_location: Optional[str] = Field(None, max_length=200)
    farm_id: Optional[int] = None  # SRS FR2.33: a farm of the register; sets the farm's name too
    breed: Optional[str] = None
    birth_weight_epd: Optional[Decimal] = None
    notes: Optional[str] = None


class DonorResponse(DonorBase, AnimalStatusFields):  # + status, its date and reason (FR2.27)
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    # False once deactivated: kept for the records that name it (FR2.13).
    active: bool = True
    donor_id: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
