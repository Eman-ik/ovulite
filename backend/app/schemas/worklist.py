"""The veterinarian's worklist (SRS FR4.12, FR4.21; app/services/worklist.py). Answers only: no rules here."""
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel

from app.schemas.field_rules import PlannedTransferResponse


class WorklistTreatment(BaseModel):
    enrollment_id: int
    recipient_id: int
    recipient_tag: Optional[str]
    protocol_name: Optional[str]
    step_name: str
    due_date: date
    days_from_today: int
    state: str
    treatment: Optional[str]
    is_transfer_day: bool


class WorklistTransferDay(BaseModel):
    enrollment_id: int
    recipient_id: int
    recipient_tag: Optional[str]
    protocol_name: Optional[str]
    transfer_due_date: date
    state: Literal["today", "overdue"]
    eligibility: Optional[str]  # the latest evaluation's, or none recorded


class WorklistCheck(BaseModel):
    transfer_id: int
    et_number: Optional[int]
    et_date: date
    recipient_id: Optional[int]
    recipient_tag: Optional[str]
    farm: Optional[str]
    days_since_transfer: int
    last_check_date: Optional[date]
    last_result: Optional[str]
    kind: Literal["first", "recheck", "second"]
    state: Literal["due", "overdue", "to schedule"]
    detail: str


class WorklistInsemination(BaseModel):
    cycle_id: int
    code: Optional[str]
    animal_tag: str
    recipient_id: Optional[int]
    client: Optional[str]
    insemination_date: Optional[date]
    sire: Optional[str]
    status: str
    days_since: Optional[int]
    overdue: bool


class WorklistInseminationStep(BaseModel):
    """A step of an insemination protocol still to give (SRS FR4.33): overdue, due today or within the week."""
    cycle_id: int
    recipient_id: Optional[int]
    animal_tag: str
    protocol_name: Optional[str]
    step_name: str
    due_date: date
    days_from_today: int
    state: str
    treatment: Optional[str]


class WorklistWindows(BaseModel):
    """The days the lists follow (SRS Appendix F), so the screen can say them."""
    first_check_from: int
    first_check_until: int
    recheck_overdue_after: int
    insemination_check_due: int
    insemination_check_overdue: int
    treatment_days_ahead: int


class WorklistResponse(BaseModel):
    today: date
    windows: WorklistWindows
    treatments: list[WorklistTreatment]
    transfer_days: list[WorklistTransferDay]
    checks: list[WorklistCheck]
    # Null for a role that does not read inseminations: the part is left out, never shown as empty.
    inseminations: Optional[list[WorklistInsemination]]
    # FR4.33: the steps of cycles running an insemination protocol; null, like the above, for the other roles.
    insemination_steps: Optional[list[WorklistInseminationStep]] = None
    # Open planned transfers (FR4.19), soonest first; a stale one (2 days past its day) is listed for action.
    planned_transfers: list[PlannedTransferResponse]
