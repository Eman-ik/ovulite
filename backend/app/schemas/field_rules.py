"""Planned transfers and the treatment cycle's outcome (SRS FR4.19, FR4.29; migration 035; app/services/field_rules.py).

Requests refuse unknown fields; answers carry no rules.
"""
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.rules import RecordDate, Written


class PlannedTransferCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_id: int
    embryo_id: int
    planned_date: date
    enrollment_id: Optional[int] = None
    notes: Optional[str] = Field(None, max_length=1000)


class PlannedTransferCancel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Written = Field(min_length=3, max_length=500)
    embryo_fate: Literal["Returned to stock", "Discarded"]


class CycleEnd(BaseModel):
    """Transferred is not offered: a cycle ends Transferred when its recipient's transfer is saved."""
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["Inseminated", "Not transferred", "Cancelled"]
    reason: Optional[str] = Field(None, max_length=500)
    ended_on: Optional[RecordDate] = None


class PlannedTransferResponse(BaseModel):
    planned_id: int
    recipient_id: int
    recipient_tag: Optional[str]
    embryo_id: int
    embryo: str  # stage, grade, fresh or frozen, as recorded
    embryo_status: Optional[str]
    planned_date: date
    enrollment_id: Optional[int]
    status: Literal["Planned", "Done", "Cancelled"]
    # For an open plan: upcoming, today, past (1–2 days after its day) or stale (listed for action, Appendix F).
    state: Optional[Literal["upcoming", "today", "past", "stale"]]
    cancel_reason: Optional[str]
    embryo_fate: Optional[str]
    transfer_id: Optional[int]
    notes: Optional[str]
    created_at: Optional[datetime]
    ended_at: Optional[datetime]
    version: int
    order_code: Optional[str] = None  # the order of its embryo (DEC-184)
    # DEC-186: why her open plan cannot be carried out (sold, dead, culled or deactivated by its day), or None.
    recipient_gone: Optional[str] = None
