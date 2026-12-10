"""Pydantic schemas for ET Transfer CRUD operations."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator, model_validator

from app.schemas.rules import EtNumber, HeatDay, PregnantDays
from app.services.record_dates import check_record_date


def decimal_text(value: Decimal) -> str:
    """A stored decimal without the zeros its column pads it with: NUMERIC(5,2) holds a CL of 18 mm as 18.00.

    Sending 18.00 would claim a precision nobody measured; most CL sizes are recorded in whole millimetres.
    """
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


# A CL size as the API sends it (migration 020 stores it to 0.01 mm): 18, 18.5 or 10.25, never 18.00.
CLSize = Annotated[Decimal, PlainSerializer(decimal_text, return_type=str, when_used="json")]


FETAL_SEXES = ("Male", "Female", "Not determined")  # SRS FR4.25


class ETTransferFields(BaseModel):
    """A transfer's columns as stored, with no input rules.

    Responses use this. Records loaded before the rules below existed can break them (a first check dated before
    the transfer, a second result of 'Calved'), and validating responses against the rules turned one such record
    into a 500 for the whole list. Responses report those records instead; see ``data_issues``.
    """

    model_config = ConfigDict(allow_inf_nan=False)
    et_number: Optional[int] = None
    lab: Optional[str] = None
    satellite: Optional[str] = None
    customer_id: Optional[str] = None
    # The client the transfer was done for (migration 023); customer_id above is the register's customer column.
    client_id: Optional[int] = None
    et_date: date
    farm_location: Optional[str] = None
    farm_id: Optional[int] = None  # SRS FR2.33: a farm of the register; sets the farm's name too
    # The site this record belongs to. ``farm_location`` above is the
    # imported free text, kept as the source record; new writes should
    # set this instead. See app/models/laboratory.py.
    laboratory_id: Optional[int] = None
    recipient_id: Optional[int] = None
    bc_score: Optional[Decimal] = None
    cl_side: Optional[str] = None
    cl_measure_mm: Optional[CLSize] = None
    protocol_id: Optional[int] = None
    heat_observed: Optional[bool] = None
    heat_day: Optional[int] = None
    # SRS FR4.27 (migration 039): the observed estrus date; required on a natural-heat protocol (protocol_rules).
    estrus_date: Optional[date] = None
    embryo_id: Optional[int] = None
    technician_id: Optional[int] = None
    assistant_name: Optional[str] = None
    # SRS FR4.3 (migration 047): the transfer's side, location, difficulty and notes, all optional.
    transfer_side: Optional[Literal["Left", "Right"]] = None
    transfer_location: Optional[str] = Field(None, max_length=100)
    transfer_difficulty: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = Field(None, max_length=5000)
    pc1_date: Optional[date] = None
    pc1_result: Optional[str] = None
    pc2_date: Optional[date] = None
    pc2_result: Optional[str] = None
    fetal_sexing: Optional[str] = None
    days_in_pregnancy: Optional[int] = None


class ETTransferBase(ETTransferFields):
    """Input rules for a transfer that is created or edited."""

    bc_score: Optional[Decimal] = Field(default=None, ge=1, le=5)
    heat_day: Optional[HeatDay] = None
    days_in_pregnancy: Optional[PregnantDays] = None

    @field_validator("et_date", "pc1_date", "pc2_date", "estrus_date")
    @classmethod
    def validate_dates(cls, v: date | None, info) -> date | None:
        # SRS FR4.28: not in the future, nor before 1 January 2000.
        names = {"et_date": "Transfer date", "pc1_date": "First pregnancy check date",
                 "pc2_date": "Second pregnancy check date", "estrus_date": "Observed estrus date"}
        return check_record_date(v, names[info.field_name])

    @field_validator("cl_side")
    @classmethod
    def validate_cl_side(cls, v: str | None) -> str | None:
        if v is not None and v not in ("Left", "Right"):
            raise ValueError("CL side must be 'Left' or 'Right'")
        return v

    @field_validator("cl_measure_mm")
    @classmethod
    def validate_cl_measure(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and (v < 0 or v > 50):
            raise ValueError("CL measure must be between 0 and 50 mm")
        # SRS DR-1: stored to 0.01 mm (migration 020). A third decimal would be rounded by the database without a word.
        if v is not None and v.is_finite() and v.normalize().as_tuple().exponent < -2:
            raise ValueError("CL measure is recorded to 0.01 mm at most")
        return v

    @field_validator("pc1_result")
    @classmethod
    def validate_pc1_result(cls, v: str | None) -> str | None:
        if v is not None and v not in ("Pregnant", "Open", "Recheck"):
            raise ValueError("PC1 result must be 'Pregnant', 'Open', or 'Recheck'")
        return v

    @model_validator(mode="after")
    def check_dates(self):
        # SRS FR4.13: each refusal names the conflicting dates (the caller's own values, nothing internal).
        if self.estrus_date and self.et_date and self.estrus_date > self.et_date:
            raise ValueError(f"The observed estrus date ({self.estrus_date}) cannot be after the transfer ({self.et_date})")
        if self.pc1_date and self.pc1_date < self.et_date:
            raise ValueError(f"First pregnancy check ({self.pc1_date}) cannot precede transfer ({self.et_date})")
        if self.pc2_date and self.pc2_date < (self.pc1_date or self.et_date):
            raise ValueError(f"Second pregnancy check ({self.pc2_date}) cannot precede transfer or first check "
                             f"({self.pc1_date or self.et_date})")
        if self.pc2_result is not None and self.pc2_result not in {"Pregnant", "Open", "Recheck"}:
            raise ValueError("Second pregnancy result must be Pregnant, Open or Recheck")
        # SRS FR4.25: fetal sex is recorded only on a Pregnant result (a sex that disagrees with the semen's sorted
        # sex is flagged on the transfer, app/services/field_checks.py).
        if self.fetal_sexing is not None:
            if self.fetal_sexing not in FETAL_SEXES:
                raise ValueError("Fetal sex must be Male, Female or Not determined")
            if "Pregnant" not in (self.pc1_result, self.pc2_result):
                raise ValueError("Fetal sex is recorded only on a Pregnant check result")
        return self


class ETTransferCreate(ETTransferBase):
    pass


class ETTransferNew(ETTransferCreate):
    """A new transfer: the recipient (SRS BR4.3) is required; its ET number (FR2.3, FR2.16) is the next one, given by the
    server when the request sends none (owner, 10 December 2026, DEC-178), as an order's code and a client's are.

    Not on ETTransferCreate: the update route validates a merged record through that class, and older rows
    without a recipient or an ET number must stay editable. The CL measure stays optional; the SRS does not
    require it. The ET number became required in PLAN step 2.2, as recommended in PLAN section 13.
    """
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    recipient_id: int
    et_number: Optional[EtNumber] = None  # DEC-178: none sent, the next one after the organization's last


class ETTransferUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    et_number: Optional[EtNumber] = None
    lab: Optional[str] = None
    satellite: Optional[str] = None
    customer_id: Optional[str] = None
    client_id: Optional[int] = None
    et_date: Optional[date] = None
    farm_location: Optional[str] = None
    farm_id: Optional[int] = None  # SRS FR2.33: a farm of the register; sets the farm's name too
    laboratory_id: Optional[int] = None
    recipient_id: Optional[int] = None
    bc_score: Optional[Decimal] = None
    cl_side: Optional[str] = None
    cl_measure_mm: Optional[Decimal] = None
    protocol_id: Optional[int] = None
    heat_observed: Optional[bool] = None
    heat_day: Optional[int] = None
    estrus_date: Optional[date] = None  # SRS FR4.27
    embryo_id: Optional[int] = None
    technician_id: Optional[int] = None
    assistant_name: Optional[str] = None
    # SRS FR4.3 (migration 047): the transfer's side, location, difficulty and notes, all optional.
    transfer_side: Optional[Literal["Left", "Right"]] = None
    transfer_location: Optional[str] = Field(None, max_length=100)
    transfer_difficulty: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = Field(None, max_length=5000)
    pc1_date: Optional[date] = None
    pc1_result: Optional[str] = None
    pc2_date: Optional[date] = None
    pc2_result: Optional[str] = None
    fetal_sexing: Optional[str] = None
    days_in_pregnancy: Optional[int] = None


class ETTransferResponse(ETTransferFields):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    transfer_id: int
    created_at: datetime
    updated_at: datetime
    # Set only on a voided transfer, which only an administrator reads (SRS FR2.47, migration 026).
    voided_at: Optional[datetime] = None
    void_reason: Optional[str] = None
    # Lost to follow-up: the recipient could not be checked (SRS FR4.20, migration 033).
    follow_up_lost_on: Optional[date] = None
    follow_up_lost_reason: Optional[str] = None
    follow_up_lost_note: Optional[str] = None
    # Why the transfer went ahead to a recipient evaluated Not Recommended (SRS FR4.18, migration 035).
    eligibility_override_reason: Optional[str] = None
    # Reminders that do not block the save, for example a recipient whose pregnancy has no recorded outcome
    # (FR4.15, DEC-87). Set on the response to a create or an update only.
    notices: list[str] = []
    # Timing that cannot be right, flagged and never refused (SRS FR3.14, app/services/lab_timing.py): a frozen
    # embryo transferred too soon after its OPU. Worked out from the records on every read.
    timing_flags: list[str] = []
    # Warnings from what is recorded (SRS FR4.16, FR4.17, FR4.22, FR4.25; app/services/field_checks.py): synchrony,
    # the side against the CL, the first check's day, fetal sex against the semen. Never refused, never stored.
    field_warnings: list[str] = []

    model_config = {"from_attributes": True}


class ETTransferDetail(ETTransferResponse):
    """Extended response with joined entity names for table display."""
    client_name: Optional[str] = None
    donor_tag: Optional[str] = None
    donor_breed: Optional[str] = None
    sire_name: Optional[str] = None
    recipient_tag: Optional[str] = None
    technician_name: Optional[str] = None
    protocol_name: Optional[str] = None
    embryo_stage: Optional[int] = None
    embryo_grade: Optional[int] = None
    fresh_or_frozen: Optional[str] = None
    # Input rules this stored record breaks. Empty for records that would be accepted today.
    data_issues: list[str] = []
    # Unresolved review flags an import recorded on this case (case_metadata.data.review_flags).
    open_questions: int = 0
