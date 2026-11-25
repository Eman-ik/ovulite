"""Pydantic schemas for Protocol Log CRUD operations.

A protocol log entry records one step of a synchronization protocol
(e.g. a CIDR insertion, a GnRH injection) actually administered for a
given ET transfer — distinct from the Protocol template itself.
"""

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.schemas.rules import RecordDate


class ProtocolLogBase(BaseModel):
    transfer_id: Optional[int] = None
    protocol_id: Optional[int] = None
    # A treatment belongs to an enrolled animal. transfer_id is retained only
    # for callers written before synchronization enrollments existed.
    enrollment_id: Optional[int] = None
    step_id: Optional[int] = None
    step_name: Optional[str] = None
    step_date: Optional[date] = None
    drug_name: Optional[str] = None
    dosage: Optional[str] = None
    notes: Optional[str] = None


class ProtocolLogCreate(ProtocolLogBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    step_date: Optional[RecordDate] = None


class ProtocolLogUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    transfer_id: Optional[int] = None
    protocol_id: Optional[int] = None
    enrollment_id: Optional[int] = None
    step_id: Optional[int] = None
    step_name: Optional[str] = None
    step_date: Optional[date] = None
    drug_name: Optional[str] = None
    dosage: Optional[str] = None
    notes: Optional[str] = None


class ProtocolLogResponse(ProtocolLogBase):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    log_id: int
    created_at: datetime

    model_config = {"from_attributes": True}
