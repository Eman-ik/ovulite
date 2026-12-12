"""Schemas for the frozen embryo bank (migration 029; SRS FR3.16 to FR3.20, FR3.23)."""
import re
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.rules import RecordDate, Written

from app.services.record_dates import check_record_date


def _filled(value: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError("cannot be blank")
    return cleaned


# The bank's names (owner, 11 December 2026, DEC-179), as the programme's tanks are written: a tank has a name, a
# canister is a letter, a cane (or goblet) and a straw's position are whole numbers from 1. Two digits are the format
# (the most a written label holds), not a capacity: a cane holds the positions added to it, numbered from 1.
_TANK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 \-]{0,38}[A-Za-z0-9]$|^[A-Za-z0-9]$")
_NUMBER = re.compile(r"^[1-9][0-9]?$")


def _tank(value: str) -> str:
    v = " ".join(_filled(value).split())
    if not _TANK.match(v):
        raise ValueError("a tank's name is letters, numbers, spaces and hyphens, for example Tank 5")
    return v


def _canister(value: str) -> str:
    v = _filled(value).upper()
    if not re.fullmatch(r"[A-Z]", v):
        raise ValueError("a canister is one letter, A to Z")
    return v


def _number(what: str):
    def check(value: str) -> str:
        v = _filled(str(value))
        if not _NUMBER.match(v):
            raise ValueError(f"{what} is a whole number from 1 to 99")
        return v
    return check


class StorageLocationCreate(BaseModel):
    """One straw position: tank, canister, cane (or goblet), position, as the bank names them."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    tank: str = Field(max_length=40)
    canister: str = Field(max_length=40)
    cane: str = Field(max_length=40)
    position: str = Field(max_length=20)
    notes: Optional[str] = None

    _tank_ok = field_validator("tank")(lambda cls, v: _tank(v))
    _canister_ok = field_validator("canister")(lambda cls, v: _canister(v))
    _cane_ok = field_validator("cane")(lambda cls, v: _number("a cane or goblet")(v))
    _position_ok = field_validator("position")(lambda cls, v: _number("a straw's position")(v))


class StoragePlacesAdd(BaseModel):
    """Straw positions added to one cane (DEC-179): the next numbers after its last, as many as asked (1 to 50)."""
    model_config = ConfigDict(extra="forbid")
    tank: str = Field(max_length=40)
    canister: str = Field(max_length=40)
    cane: str = Field(max_length=40)
    count: int = Field(ge=1, le=50, description="How many positions to add, at most 50 at a time")

    _tank_ok = field_validator("tank")(lambda cls, v: _tank(v))
    _canister_ok = field_validator("canister")(lambda cls, v: _canister(v))
    _cane_ok = field_validator("cane")(lambda cls, v: _number("a cane or goblet")(v))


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


class EmbryoFreezeCreate(BaseModel):
    """Freeze a fresh embryo (DEC-180): the day, how, by whom and the straw's label; then it is placed in the bank."""
    model_config = ConfigDict(extra="forbid")
    freezing_date: RecordDate
    freezing_method: Optional[Literal["Slow freezing", "Vitrification", "Direct transfer", "Other"]] = None
    frozen_by_technician_id: Optional[int] = None
    straw_label: Optional[str] = Field(default=None, max_length=60)
    notes: Optional[str] = Field(default=None, max_length=2000)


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
    code: Optional[str] = None  # DEC-188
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
