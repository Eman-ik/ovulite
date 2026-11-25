"""Pydantic schemas for Recipient CRUD operations."""

from datetime import date, datetime
from typing import Optional

from app.schemas.animal_status import AnimalStatusFields
from app.schemas.rules import BirthDate, CowOrHeifer, ReproductiveStatus, Written
from pydantic import BaseModel, Field, ConfigDict


class RecipientBase(BaseModel):
    tag_id: str
    farm_location: Optional[str] = None
    farm_id: Optional[int] = None  # SRS FR2.33: a farm of the register; sets the farm's name too
    # The site this record belongs to. ``farm_location`` above is the
    # imported free text, kept as the source record; new writes should
    # set this instead. See app/models/laboratory.py.
    laboratory_id: Optional[int] = None
    cow_or_heifer: Optional[str] = None
    breed: Optional[str] = None
    birth_date: Optional[date] = None
    parity: Optional[int] = Field(default=None, ge=0, le=20)
    reproductive_status: Optional[str] = None
    reproductive_disorders: Optional[str] = None
    previous_ai_count: Optional[int] = Field(default=None, ge=0, le=50)
    previous_et_count: Optional[int] = Field(default=None, ge=0, le=50)
    notes: Optional[str] = None


class RecipientCreate(RecipientBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    tag_id: Written
    birth_date: Optional[BirthDate] = None
    cow_or_heifer: CowOrHeifer = None
    reproductive_status: ReproductiveStatus = None


class RecipientUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    # Deactivated instead of deleted (FR2.13, migration 026); true brings it back.
    active: Optional[bool] = None
    tag_id: Optional[str] = None
    farm_location: Optional[str] = None
    farm_id: Optional[int] = None  # SRS FR2.33: a farm of the register; sets the farm's name too
    laboratory_id: Optional[int] = None
    cow_or_heifer: CowOrHeifer = None
    breed: Optional[str] = None
    birth_date: Optional[date] = None
    parity: Optional[int] = Field(default=None, ge=0, le=20)
    reproductive_status: ReproductiveStatus = None
    reproductive_disorders: Optional[str] = None
    previous_ai_count: Optional[int] = Field(default=None, ge=0, le=50)
    previous_et_count: Optional[int] = Field(default=None, ge=0, le=50)
    notes: Optional[str] = None


class RecipientResponse(RecipientBase, AnimalStatusFields):  # + status, its date and reason (FR2.27)
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    # False once deactivated: kept for the records that name it (FR2.13).
    active: bool = True
    recipient_id: int
    # SRS FR2.28: the same animal's donor record, if she has one.
    donor_id: Optional[int] = None
    # Derived from birth_date on read, so it can never be a stale stored value.
    age_years: Optional[float] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
