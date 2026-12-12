"""Pydantic schemas for Embryo CRUD operations."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.rules import RecordDate, StoredUntil

# Ordered as the embryo moves through the lab, which is also the order the
# frontend offers them in.
EMBRYO_STATUSES = (
    "In Culture",
    "Transferable",
    "Frozen",
    # Set only by its thaw record (migration 029, FR3.20); never frozen again.
    "Thawed",
    "Assigned",
    "Transferred",
    "Discarded",
    # Set only by its release (migration 050, FR3.15): to a client or sold; final, not discarded.
    "Released",
)
FREEZING_METHODS = ("Slow freezing", "Vitrification", "Direct transfer", "Other")


class EmbryoBase(BaseModel):
    donor_id: Optional[int] = None
    sire_id: Optional[int] = None
    opu_id: Optional[int] = None
    ivf_batch_id: Optional[int] = None
    opu_date: Optional[date] = None
    stage: Optional[int] = None
    grade: Optional[int] = None
    fresh_or_frozen: Optional[str] = None
    cane_number: Optional[str] = None
    freezing_date: Optional[date] = None
    status: Optional[str] = None
    discarded_reason: Optional[str] = None
    # SRS FR3.5 (migration 047): IVF (from its IVF batch), MOET or Brought in (from elsewhere, no batch).
    origin: Optional[Literal["IVF", "MOET", "Brought in"]] = None
    origin_note: Optional[str] = Field(None, max_length=500)
    notes: Optional[str] = None
    # The frozen embryo bank (migration 029, FR3.17, FR3.18). The place is set by a placement or move, not here.
    freezing_method: Optional[str] = None
    frozen_by_technician_id: Optional[int] = None
    straw_label: Optional[str] = None
    owner_client_id: Optional[int] = None
    order_line_id: Optional[int] = None
    storage_end_date: Optional[date] = None

    @field_validator("stage")
    @classmethod
    def validate_stage(cls, v: int | None) -> int | None:
        if v is not None and not (1 <= v <= 9):
            raise ValueError("Embryo stage must be between 1 and 9")
        return v

    @field_validator("grade")
    @classmethod
    def validate_grade(cls, v: int | None) -> int | None:
        if v is not None and not (1 <= v <= 4):
            raise ValueError("Embryo grade must be between 1 and 4")
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str | None) -> str | None:
        if v is not None and v not in EMBRYO_STATUSES:
            raise ValueError(f"Status must be one of: {', '.join(EMBRYO_STATUSES)}")
        return v

    @field_validator("fresh_or_frozen")
    @classmethod
    def validate_fresh_or_frozen(cls, v: str | None) -> str | None:
        if v is not None and v not in ("Fresh", "Frozen"):
            raise ValueError("Must be 'Fresh' or 'Frozen'")
        return v

    @field_validator("freezing_method")
    @classmethod
    def validate_freezing_method(cls, v: str | None) -> str | None:
        if v is not None and v not in FREEZING_METHODS:
            raise ValueError(f"Freezing method must be one of: {', '.join(FREEZING_METHODS)}")
        return v


class EmbryoCreate(EmbryoBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    opu_date: Optional[RecordDate] = None
    freezing_date: Optional[RecordDate] = None
    storage_end_date: Optional[StoredUntil] = None


class EmbryoUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    donor_id: Optional[int] = None
    sire_id: Optional[int] = None
    opu_id: Optional[int] = None
    ivf_batch_id: Optional[int] = None
    opu_date: Optional[date] = None
    stage: Optional[int] = None
    grade: Optional[int] = None
    fresh_or_frozen: Optional[str] = None
    cane_number: Optional[str] = None
    freezing_date: Optional[date] = None
    status: Optional[str] = None
    discarded_reason: Optional[str] = None
    # SRS FR3.5 (migration 047): IVF (from its IVF batch), MOET or Brought in (from elsewhere, no batch).
    origin: Optional[Literal["IVF", "MOET", "Brought in"]] = None
    origin_note: Optional[str] = Field(None, max_length=500)
    notes: Optional[str] = None
    # The frozen embryo bank (migration 029, FR3.17, FR3.18). The place is set by a placement or move, not here.
    freezing_method: Optional[str] = None
    frozen_by_technician_id: Optional[int] = None
    straw_label: Optional[str] = None
    owner_client_id: Optional[int] = None
    order_line_id: Optional[int] = None
    storage_end_date: Optional[date] = None


class EmbryoResponse(EmbryoBase):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    embryo_id: int
    code: Optional[str] = None  # EM-<year>-<nnnn>, the server's (DEC-188)
    # Where it is in the bank now, or null: "location not recorded" for a frozen embryo (FR3.23).
    storage_location_id: Optional[int] = None
    storage_location_label: Optional[str] = None
    ai_grade: Optional[int] = None
    ai_viability: Optional[Decimal] = None
    # SRS FR3.15 (migration 050): released to a client or sold, when and where.
    released_on: Optional[date] = None
    released_to: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class EmbryoCode(BaseModel):
    """An embryo's number and its code (DEC-188)."""
    embryo_id: int
    code: str
