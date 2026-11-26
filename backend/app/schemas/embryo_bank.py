"""Schemas for the frozen embryo bank (migration 029; SRS FR3.16 to FR3.20, FR3.23)."""
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.rules import RecordDate, Written

from app.services.record_dates import check_record_date


def _filled(value: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError("cannot be blank")
    return cleaned


class StorageLocationCreate(BaseModel):
    """One straw position: tank, canister, cane (or goblet), position, as the bank names them."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    tank: str = Field(max_length=40)
    canister: str = Field(max_length=40)
    cane: str = Field(max_length=40)
    position: str = Field(max_length=20)
    notes: Optional[str] = None

    _filled = field_validator("tank", "canister", "cane", "position")(lambda cls, v: _filled(v))


class StorageLocationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tank: Optional[str] = Field(default=None, max_length=40)
    canister: Optional[str] = Field(default=None, max_length=40)
    cane: Optional[str] = Field(default=None, max_length=40)
    position: Optional[str] = Field(default=None, max_length=20)
    notes: Optional[str] = None
    active: Optional[bool] = None


class StorageLocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    location_id: int
    tank: str
    canister: str
    cane: str
    position: str
    label: str
    notes: Optional[str] = None
    active: bool
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8)
    # The embryo in this straw now, if any.
    embryo_id: Optional[int] = None


class EmbryoMoveCreate(BaseModel):
    """Place a frozen embryo in the bank, or move it: the first placement is a move from nowhere (FR3.19)."""
    model_config = ConfigDict(extra="forbid")
    to_location_id: int
    moved_on: RecordDate
    technician_id: Optional[int] = None
    notes: Optional[str] = None


class EmbryoMoveResponse(BaseModel):
    move_id: int
    embryo_id: int
    from_location_id: Optional[int] = None
    from_location: Optional[str] = None
    to_location_id: int
    to_location: str
    moved_on: date
    technician_id: Optional[int] = None
    recorded_by: Optional[str] = None
    notes: Optional[str] = None


class EmbryoThawCreate(BaseModel):
    """The thaw (FR3.20): when, who, whether it survived, and optionally its stage and grade after thawing."""
    model_config = ConfigDict(extra="forbid")
    thawed_at: datetime
    survived: bool
    technician_id: Optional[int] = None
    stage: Optional[int] = Field(default=None, ge=1, le=9)
    grade: Optional[int] = Field(default=None, ge=1, le=3)
    notes: Optional[str] = None


class EmbryoThawResponse(BaseModel):
    thaw_id: int
    embryo_id: int
    thawed_at: datetime
    survived: bool
    technician_id: Optional[int] = None
    stage: Optional[int] = None
    grade: Optional[int] = None
    from_location: Optional[str] = None
    transfer_id: Optional[int] = None
    recorded_by: Optional[str] = None
    notes: Optional[str] = None
    embryo_status: str


class EmbryoBankRecord(BaseModel):
    """An embryo's place in the bank, its freezing, owner, moves and thaw. "Not recorded" is said, never invented."""
    embryo_id: int
    status: Optional[str] = None
    fresh_or_frozen: Optional[str] = None
    location: str
    freezing: str
    freezing_date: Optional[date] = None
    freezing_method: Optional[str] = None
    frozen_by_technician_id: Optional[int] = None
    straw_label: Optional[str] = None
    owner: str
    owner_client_id: Optional[int] = None
    order_line_id: Optional[int] = None
    storage_end_date: Optional[date] = None
    moves: list[EmbryoMoveResponse]
    thaw: Optional[EmbryoThawResponse] = None


class EmbryoReleaseCreate(BaseModel):
    """SRS FR3.15: the embryo released to a client or sold: when, and its destination."""
    model_config = ConfigDict(extra="forbid")
    released_on: date
    released_to: Written = Field(min_length=2, max_length=500)
    notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("released_on")
    @classmethod
    def plausible(cls, value: date) -> date:
        return check_record_date(value, "Release date")


class BankStockCountCreate(BaseModel):
    """SRS FR3.22: straws counted in a tank, or one canister of it."""
    model_config = ConfigDict(extra="forbid")
    tank: Written = Field(min_length=1, max_length=40)
    canister: Optional[str] = Field(default=None, max_length=40)
    counted_on: date
    straws_counted: int = Field(ge=0, le=100000)
    notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("counted_on")
    @classmethod
    def plausible(cls, value: date) -> date:
        return check_record_date(value, "Count date")

    @field_validator("tank", "canister")
    @classmethod
    def trimmed(cls, value):
        return value.strip() or None if isinstance(value, str) else value
