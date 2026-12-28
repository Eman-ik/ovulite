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
    old: bool = False  # DEC-206: overdue more than OLD_AFTER_DAYS: folded below today's work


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
    order_id: Optional[int] = None  # the client order the transfer serves (DEC-175)
    order_code: Optional[str] = None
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
    old: bool = False  # DEC-206


class WorklistWindows(BaseModel):
    """The days the lists follow (SRS Appendix F), so the screen can say them."""
    first_check_from: int
    first_check_until: int
    recheck_overdue_after: int
    insemination_check_due: int
    insemination_check_overdue: int
    treatment_days_ahead: int
    old_after_days: int = 14  # DEC-206: an overdue step older than this is folded


class WorklistOrderStart(BaseModel):
    """A started client order whose first work (OPU or insemination) no record serves yet (DEC-173)."""
    order_id: int
    code: Optional[str]
    client_name: Optional[str]
    kind: Literal["OPU", "Insemination"]
    planned_on: date
    days_from_today: int
    state: Literal["overdue", "today", "upcoming"]
    assigned_to_id: Optional[int]
    assigned_to_name: Optional[str]
    assigned_to_me: bool
    donors: list[str]
    farm: Optional[str]
    pregnancies_ordered: Optional[int]
    line_id: Optional[int] = None
    link: str = ""  # the form the work starts on, filled from the order (DEC-178)


class WorklistOrderStep(BaseModel):
    """A client order's next step after its first work, from the records (DEC-174): IVF, embryos or transfer."""
    key: str
    order_id: int
    code: Optional[str]
    client_name: Optional[str]
    line_id: Optional[int]  # null: a step of the whole order (DEC-176)
    # DEC-176: a shortfall to choose for, frozen embryos to thaw and transfer, another OPU, embryos to discard, the
    # client to tell, a storage ending.
    step: Literal["ivf", "embryos", "transfer", "shortfall", "frozen", "opu", "discard", "tell", "storage", "handover",
                  "remaining", "complete",  # DEC-192
                  "planned", "inseminate", "culture", "freeze", "recipients", "not_started",  # DEC-202
                  "unconfirmed", "ended"]  # DEC-206: a handover no longer confirmed; an order ended mid-work
    title: str
    detail: str
    team: Literal["Laboratory", "Veterinarians", "Administrators", "Team"]
    due_on: Optional[date]
    state: Literal["overdue", "due", "upcoming"]
    link: str
    count: Optional[int]
    assigned_to_id: Optional[int]
    assigned_to_name: Optional[str]
    for_me: bool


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
    # DEC-173: started client orders waiting for their first work, soonest first.
    orders_to_start: list[WorklistOrderStart] = []
    order_steps: list[WorklistOrderStep] = []
