"""An animal's status, as sent and as read (SRS FR2.27, migration 038; rules in app/services/animal_status.py)."""
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.record_dates import check_record_date

AnimalStatus = Literal["Active", "Sold or moved", "Died", "Culled"]


class AnimalStatusFields(BaseModel):
    """The status every donor, recipient and sire answer carries (no rules: a response reads what is stored)."""
    status: str = "Active"
    status_date: Optional[date] = None
    status_reason: Optional[str] = None


class AnimalStatusChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    status: AnimalStatus
    status_date: Optional[date] = None
    reason: str = Field(..., min_length=1, max_length=500)

    @field_validator("status_date")
    @classmethod
    def _dated(cls, value: Optional[date]) -> Optional[date]:
        return check_record_date(value, "The status date")


class AnimalStatusChangeResponse(BaseModel):
    change_id: int
    status: str
    status_date: Optional[date] = None
    reason: str
    changed_by: Optional[str] = None
    changed_at: datetime
