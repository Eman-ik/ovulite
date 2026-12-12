"""Schemas for the veterinarian / ET workflow.

Every optional field is genuinely optional: a vet records what they observed,
and an unrecorded finding stays null rather than being defaulted to something
that reads as an observation.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator, ConfigDict

from app.schemas.rules import RecordDate, WithinAYear, Written
from app.services.record_dates import check_record_date

Eligibility = Literal["Excellent", "Acceptable", "Not Recommended"]
Quality = Literal["Good", "Fair", "Poor"]
Side = Literal["Left", "Right"]
CheckResult = Literal["Pregnant", "Open", "Recheck", "Lost"]
# SRS FR4.23 (migration 033).
CheckMethod = Literal["Ultrasound", "Rectal Palpation", "Blood Test (PAG)", "Blood Test (P4)"]
CalvingOutcome = Literal["Live Birth", "Stillbirth", "Abortion"]
CalfSex = Literal["Male", "Female", "Unknown"]


# ── Recipient evaluation ─────────────────────────────────


class RecipientEvaluationBase(BaseModel):
    evaluation_date: date
    technician_id: Optional[int] = None
    cl_present: Optional[bool] = None
    cl_side: Optional[Side] = None
    cl_diameter_mm: Optional[Decimal] = Field(default=None, ge=0, le=60)
    cl_quality: Optional[Quality] = None
    follicle_count: Optional[int] = Field(default=None, ge=0, le=100)
    largest_follicle_mm: Optional[Decimal] = Field(default=None, ge=0, le=60)
    uterine_tone: Optional[Quality] = None
    progesterone_ng_ml: Optional[Decimal] = Field(default=None, ge=0, le=100)
    body_condition_score: Optional[Decimal] = Field(default=None, ge=1, le=5)
    eligibility: Optional[Eligibility] = None
    notes: Optional[str] = None
    transfer_id: Optional[int] = None
    order_line_id: Optional[int] = None  # the order she is prepared for (DEC-184)


class RecipientEvaluationCreate(RecipientEvaluationBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    evaluation_date: RecordDate


class RecipientEvaluationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    evaluation_date: Optional[date] = None
    technician_id: Optional[int] = None
    cl_present: Optional[bool] = None
    cl_side: Optional[Side] = None
    cl_diameter_mm: Optional[Decimal] = Field(default=None, ge=0, le=60)
    cl_quality: Optional[Quality] = None
    follicle_count: Optional[int] = Field(default=None, ge=0, le=100)
    largest_follicle_mm: Optional[Decimal] = Field(default=None, ge=0, le=60)
    uterine_tone: Optional[Quality] = None
    progesterone_ng_ml: Optional[Decimal] = Field(default=None, ge=0, le=100)
    body_condition_score: Optional[Decimal] = Field(default=None, ge=1, le=5)
    eligibility: Optional[Eligibility] = None
    notes: Optional[str] = None
    transfer_id: Optional[int] = None
    order_line_id: Optional[int] = None


class RecipientEvaluationResponse(RecipientEvaluationBase):
    order_code: Optional[str] = None  # the order of order_line_id (DEC-184)
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    evaluation_id: int
    recipient_id: int
    recipient_tag: Optional[str] = None
    technician_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── Pregnancy check ──────────────────────────────────────


class PregnancyCheckBase(BaseModel):
    check_date: date
    result: CheckResult
    method: Optional[CheckMethod] = None
    technician_id: Optional[int] = None
    notes: Optional[str] = None


class PregnancyCheckCreate(PregnancyCheckBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    @field_validator("check_date")
    @classmethod
    def validate_check_date(cls, v: date) -> date:
        return check_record_date(v, "Pregnancy check date")  # SRS FR4.28


class PregnancyCheckUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    check_date: Optional[date] = None
    result: Optional[CheckResult] = None
    method: Optional[CheckMethod] = None
    technician_id: Optional[int] = None
    notes: Optional[str] = None

    @field_validator("check_date")
    @classmethod
    def validate_check_date(cls, v: Optional[date]) -> Optional[date]:
        return check_record_date(v, "Pregnancy check date")  # SRS FR4.28


class PregnancyCheckResponse(PregnancyCheckBase):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    check_id: int
    transfer_id: int
    days_post_transfer: Optional[int] = None
    technician_name: Optional[str] = None
    implausible_offset: bool = False
    """True when days_post_transfer falls outside 0-120 — a check dated before
    its own transfer, or improbably long after it. Surfaced rather than
    silently corrected, because it signals a date-entry error upstream."""
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── Calving ──────────────────────────────────────────────


class CalvingRecordFields(BaseModel):
    """A calving as stored, with no input rules. Responses use this: a stored record that breaks a rule (QA
    1 November: a calving 100 days after its transfer) made every read of its transfer fail (audit F-01)."""

    # Empty when no date was recorded (migration 022); recorded_as keeps the register's words. Never estimated.
    calving_date: Optional[date] = None
    recorded_as: Optional[str] = None
    outcome: CalvingOutcome
    calf_sex: Optional[CalfSex] = None
    calf_weight_kg: Optional[Decimal] = None
    gestation_days: Optional[int] = None
    assisted: Optional[bool] = None
    notes: Optional[str] = None
    # SRS FR4.26 (migration 049): single or twins; the second calf's own sex, outcome and weight, only for twins.
    calf_count: Optional[Literal[1, 2]] = None
    second_calf_sex: Optional[CalfSex] = None
    second_calf_outcome: Optional[Literal["Live Birth", "Stillbirth"]] = None
    second_calf_weight_kg: Optional[Decimal] = None


class CalvingRecordBase(CalvingRecordFields):
    """Input rules for a calving that is recorded."""

    calf_weight_kg: Optional[Decimal] = Field(default=None, ge=0, le=120)
    second_calf_weight_kg: Optional[Decimal] = Field(default=None, ge=0, le=120)
    gestation_days: Optional[int] = Field(default=None, ge=150, le=330)

    recorded_as: Optional[str] = Field(default=None, max_length=200)

    @field_validator("calving_date")
    @classmethod
    def validate_calving_date(cls, v: Optional[date]) -> Optional[date]:
        return check_record_date(v, "Calving date") if v is not None else v  # SRS FR4.28

    @model_validator(mode="after")
    def check_calves(self):
        # SRS FR4.26: an abortion is a pregnancy loss, with no calves; a second calf only with twins.
        second = (self.second_calf_sex, self.second_calf_outcome, self.second_calf_weight_kg)
        if self.outcome == "Abortion" and (self.calf_count is not None or any(v is not None for v in second)):
            raise ValueError("An abortion is recorded as a pregnancy loss, with no calves")
        if self.calf_count != 2 and any(v is not None for v in second):
            raise ValueError("A second calf is recorded only with twins (calf_count 2)")
        return self


class CalvingRecordCreate(CalvingRecordBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)


class CalvingRecordUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    calving_date: Optional[date] = None
    recorded_as: Optional[str] = Field(default=None, max_length=200)
    outcome: Optional[CalvingOutcome] = None
    calf_sex: Optional[CalfSex] = None
    calf_weight_kg: Optional[Decimal] = Field(default=None, ge=0, le=120)
    gestation_days: Optional[int] = Field(default=None, ge=150, le=330)
    assisted: Optional[bool] = None
    notes: Optional[str] = None
    calf_count: Optional[Literal[1, 2]] = None
    second_calf_sex: Optional[CalfSex] = None
    second_calf_outcome: Optional[Literal["Live Birth", "Stillbirth"]] = None
    second_calf_weight_kg: Optional[Decimal] = Field(default=None, ge=0, le=120)

    @field_validator("calving_date")
    @classmethod
    def validate_calving_date(cls, v: Optional[date]) -> Optional[date]:
        return check_record_date(v, "Calving date") if v is not None else v  # SRS FR4.28


class CalvingRecordResponse(CalvingRecordFields):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    calving_id: int
    # Set by the server from the date, never sent: 'not_recorded' when the register gives no date (migration 022).
    date_basis: Literal["recorded", "not_recorded"] = "recorded"
    transfer_id: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── Outcome chain (read model) ───────────────────────────


class TransferOutcomeChain(BaseModel):
    """The full clinical history of one transfer, in order."""

    transfer_id: int
    et_number: Optional[int] = None
    et_date: Optional[date]
    recipient_tag: Optional[str]
    checks: list[PregnancyCheckResponse]
    calving: Optional[CalvingRecordResponse]
    current_status: str
    """Derived from the latest check plus any calving record."""


class RetentionStage(BaseModel):
    label: str
    n: int
    """Transfers with a diagnosis at this stage."""
    pregnant: int
    rate_pct: float | None
    retained_from_previous_pct: float | None


class RetentionResponse(BaseModel):
    stages: list[RetentionStage]
    live_birth_tracked: bool
    """False while calving_records is empty — the funnel then says so instead
    of reporting a live birth rate of zero."""
    live_birth: Optional[RetentionStage] = None
    note: str


# ── Synchronization scheduling ───────────────────────────

EnrollmentStatus = Literal["Active", "Completed", "Withdrawn"]
StepState = Literal["Done", "Overdue", "Due today", "Upcoming"]


class ProtocolStepBase(BaseModel):
    day_offset: int = Field(ge=-30, le=365)
    """Days from the enrollment start date, zero-based: day_offset 0 is the
    start date itself. A protocol written as "Day 1 GnRH" is offset 0."""
    step_name: str
    drug_name: Optional[str] = None
    dosage: Optional[str] = None
    route: Optional[str] = None
    is_transfer_day: bool = False
    notes: Optional[str] = None


class ProtocolStepCreate(ProtocolStepBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    step_name: Written


class ProtocolStepUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    day_offset: Optional[int] = Field(default=None, ge=-30, le=365)
    step_name: Optional[str] = None
    drug_name: Optional[str] = None
    dosage: Optional[str] = None
    route: Optional[str] = None
    is_transfer_day: Optional[bool] = None
    notes: Optional[str] = None


class ProtocolStepResponse(ProtocolStepBase):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    step_id: int
    protocol_id: int

    model_config = {"from_attributes": True}


class EnrollmentBase(BaseModel):
    recipient_id: int
    protocol_id: int
    start_date: date
    technician_id: Optional[int] = None
    notes: Optional[str] = None


class EnrollmentCreate(EnrollmentBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    start_date: WithinAYear  # a cycle may be planned


class EnrollmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    start_date: Optional[date] = None
    status: Optional[EnrollmentStatus] = None
    withdrawn_reason: Optional[str] = None
    technician_id: Optional[int] = None
    transfer_id: Optional[int] = None
    notes: Optional[str] = None


class ScheduledStepResponse(BaseModel):
    step_id: int
    day_offset: int
    step_name: str
    drug_name: Optional[str]
    dosage: Optional[str]
    route: Optional[str]
    is_transfer_day: bool
    due_date: date
    state: StepState
    completed_on: Optional[date]
    days_from_today: int


class EnrollmentScheduleResponse(BaseModel):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    enrollment_id: int
    recipient_id: int
    recipient_tag: Optional[str]
    protocol_id: int
    protocol_name: Optional[str]
    start_date: date
    status: str
    transfer_id: Optional[int]
    steps: list[ScheduledStepResponse]
    has_schedule: bool
    """False when the protocol has no steps defined — Ovulite does not guess
    treatment days, so it says the schedule is undefined rather than showing
    an empty one as 'nothing due'."""
    next_step: Optional[ScheduledStepResponse]
    overdue_count: int
    completed_count: int
    total_steps: int
    transfer_due_date: Optional[date]
    current_stage: str
    # How the cycle ended (FR4.29, migration 035): null while Active.
    outcome: Optional[str] = None
    outcome_reason: Optional[str] = None
    ended_on: Optional[date] = None


class BoardCount(BaseModel):
    key: str
    label: str
    count: int
    is_estimated: bool = False
    basis: str
    """What was actually counted, so a number on the board can be checked."""


class VetBoardResponse(BaseModel):
    as_of: date
    counts: list[BoardCount]
    protocols_without_steps: list[str]
    """Protocols in use that have no step template yet — every enrollment on
    one of these is unschedulable until a vet defines its days."""
    note: str


class TreatmentLogCreate(BaseModel):
    """Record that a scheduled step was actually administered."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    step_id: int
    step_date: RecordDate
    drug_name: Optional[str] = None
    dosage: Optional[str] = None
    notes: Optional[str] = None
