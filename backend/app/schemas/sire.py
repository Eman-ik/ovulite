"""Pydantic schemas for Sire CRUD operations."""

from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from app.schemas.animal_status import AnimalStatusFields
from app.schemas.rules import Epd, SireSemen, Written
from pydantic import BaseModel, ConfigDict, Field, model_validator


class SireBase(BaseModel):
    name: str
    breed: Optional[str] = None
    birth_weight_epd: Optional[Decimal] = None
    semen_type: Optional[str] = None
    # SRS FR2.12 (migration 045): from the semen suppliers' list.
    semen_supplier: Optional[str] = None
    notes: Optional[str] = None
    # SRS FR2.32 (migration 050): a semen source is the stud or supplier, the bull's name and the straw batch,
    # without a full animal record.
    record_kind: Literal["Animal", "Semen source"] = "Animal"
    straw_batch: Optional[str] = Field(default=None, max_length=100)


class SireCreate(SireBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    name: Written
    birth_weight_epd: Optional[Epd] = None
    semen_type: SireSemen = None

    @model_validator(mode="after")
    def semen_source_names_its_supplier(self):
        if self.record_kind == "Semen source" and not (self.semen_supplier or "").strip():
            raise ValueError("A semen source names its stud or supplier (SRS FR2.32)")
        return self


class SireUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    # Deactivated instead of deleted (FR2.13, migration 026); true brings it back.
    active: Optional[bool] = None
    name: Optional[str] = None
    breed: Optional[str] = None
    birth_weight_epd: Optional[Decimal] = None
    semen_type: SireSemen = None
    semen_supplier: Optional[str] = None
    notes: Optional[str] = None
    record_kind: Optional[Literal["Animal", "Semen source"]] = None
    straw_batch: Optional[str] = Field(default=None, max_length=100)


class SireResponse(SireBase, AnimalStatusFields):  # + status, its date and reason (FR2.27)
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    # False once deactivated: kept for the records that name it (FR2.13).
    active: bool = True
    sire_id: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
