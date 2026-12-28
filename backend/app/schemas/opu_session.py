"""Pydantic schemas for OPU Session CRUD operations."""

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field, computed_field, field_validator, model_validator, ConfigDict

from app.schemas.rules import Count, RecordDate


class OPUSessionFields(BaseModel):
    # The donor when there is exactly one; empty for a pooled session, whose donors are listed in `donors`.
    donor_id: Optional[int] = None
    opu_date: date
    technician_id: Optional[int] = None
    farm_location: Optional[str] = None
    farm_id: Optional[int] = None  # SRS FR2.33: a farm of the register; sets the farm's name too
    # The site this record belongs to. ``farm_location`` above is the
    # imported free text, kept as the source record; new writes should
    # set this instead. See app/models/laboratory.py.
    laboratory_id: Optional[int] = None
    total_follicles: Optional[int] = None
    oocytes_recovered: Optional[int] = None
    viable_oocytes: Optional[int] = None
    grade_a_oocytes: Optional[int] = Field(default=None, ge=0, le=200)
    grade_b_oocytes: Optional[int] = Field(default=None, ge=0, le=200)
    grade_c_oocytes: Optional[int] = Field(default=None, ge=0, le=200)
    degenerated_oocytes: Optional[int] = Field(default=None, ge=0, le=200)
    oocyte_morphology_notes: Optional[str] = None
    notes: Optional[str] = None
    order_line_id: Optional[int] = None  # the client order line it serves (migration 061, optional)


class OPUSessionBase(OPUSessionFields):
    """The rules a new record meets. Responses use the fields alone (PLAN 2.6, like ETTransferFields): a stored
    row that breaks a rule written later must still be readable, not turn its list into a server error."""

    opu_date: RecordDate
    total_follicles: Optional[Count] = None
    oocytes_recovered: Optional[Count] = None
    viable_oocytes: Optional[Count] = None

    @model_validator(mode="after")
    def validate_oocyte_grades(self) -> "OPUSessionBase":
        """Graded oocytes cannot outnumber the oocytes recovered.

        Checked here rather than in the database because the grades are
        entered after recovery, often in a separate pass, and a partial tally
        is legitimate — only a tally that exceeds the total is an error.
        """
        graded = [
            self.grade_a_oocytes,
            self.grade_b_oocytes,
            self.grade_c_oocytes,
            self.degenerated_oocytes,
        ]
        if self.oocytes_recovered is not None and any(g is not None for g in graded):
            total = sum(g or 0 for g in graded)
            if total > self.oocytes_recovered:
                raise ValueError(
                    f"Graded oocytes ({total}) exceed oocytes recovered ({self.oocytes_recovered})"
                )
        return self

    @model_validator(mode="after")
    def validate_counts(self) -> "OPUSessionBase":
        if (
            self.total_follicles is not None
            and self.oocytes_recovered is not None
            and self.oocytes_recovered > self.total_follicles
        ):
            raise ValueError("oocytes_recovered cannot exceed total_follicles")
        if (
            self.oocytes_recovered is not None
            and self.viable_oocytes is not None
            and self.viable_oocytes > self.oocytes_recovered
        ):
            raise ValueError("viable_oocytes cannot exceed oocytes_recovered")
        return self


def _check_donor_ids(value: Optional[list[int]]) -> Optional[list[int]]:
    if value is not None:
        if not value:
            raise ValueError("donor_ids needs at least one donor")
        if len(set(value)) != len(value):
            raise ValueError("donor_ids lists a donor twice")
    return value


class DonorOrderLine(BaseModel):
    """DEC-206: a pooled session's donor collected for another order line than the session's own."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    donor_id: int
    order_line_id: int


def _check_donor_lines(value: Optional[list[DonorOrderLine]]) -> Optional[list[DonorOrderLine]]:
    if value is not None and len({x.donor_id for x in value}) != len(value):
        raise ValueError("donor_order_lines names a donor twice")
    return value


class OPUSessionCreate(OPUSessionBase):
    """One donor (`donor_id`), or several for a pooled session (`donor_ids`, in the order recorded; DEC-94)."""

    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    donor_ids: Optional[list[int]] = None
    donor_order_lines: Optional[list[DonorOrderLine]] = Field(None, max_length=20)  # DEC-206

    @field_validator("donor_ids")
    @classmethod
    def check_donor_ids(cls, value):
        return _check_donor_ids(value)

    @field_validator("donor_order_lines")
    @classmethod
    def check_donor_lines(cls, value):
        return _check_donor_lines(value)

    @model_validator(mode="after")
    def needs_a_donor(self) -> "OPUSessionCreate":
        if self.donor_id is None and not self.donor_ids:
            raise ValueError("An OPU session needs donor_id, or donor_ids for a pooled session")
        return self


class OPUSessionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    donor_id: Optional[int] = None
    donor_ids: Optional[list[int]] = None
    donor_order_lines: Optional[list[DonorOrderLine]] = Field(None, max_length=20)  # DEC-206

    @field_validator("donor_ids")
    @classmethod
    def check_donor_ids(cls, value):
        return _check_donor_ids(value)

    @field_validator("donor_order_lines")
    @classmethod
    def check_donor_lines(cls, value):
        return _check_donor_lines(value)
    opu_date: Optional[date] = None
    technician_id: Optional[int] = None
    farm_location: Optional[str] = None
    farm_id: Optional[int] = None  # SRS FR2.33: a farm of the register; sets the farm's name too
    laboratory_id: Optional[int] = None
    total_follicles: Optional[int] = None
    oocytes_recovered: Optional[int] = None
    viable_oocytes: Optional[int] = None
    grade_a_oocytes: Optional[int] = Field(default=None, ge=0, le=200)
    grade_b_oocytes: Optional[int] = Field(default=None, ge=0, le=200)
    grade_c_oocytes: Optional[int] = Field(default=None, ge=0, le=200)
    degenerated_oocytes: Optional[int] = Field(default=None, ge=0, le=200)
    oocyte_morphology_notes: Optional[str] = None
    notes: Optional[str] = None
    order_line_id: Optional[int] = None


class OPUSessionDonorOut(BaseModel):
    donor_id: int
    tag_id: Optional[str] = None
    position: int
    donor_tag_as_recorded: Optional[str] = None
    order_line_id: Optional[int] = None  # DEC-206: collected for another order line than the session's
    order_label: Optional[str] = None


class OPUSessionResponse(OPUSessionFields):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    opu_id: int
    # The donor's tag, or for a pooled session every tag and "(pooled)".
    donor_tag: Optional[str] = None
    donors: list[OPUSessionDonorOut] = []
    pooled: bool = False
    technician_name: Optional[str] = None
    order_label: Optional[str] = None  # "CO-2026-05, line 1"
    order_id: Optional[int] = None  # that line's order
    # SRS FR2.49, REL-10 (Phase 4b): the rules a stored record breaks; listed and counted all the same.
    data_issues: list[str] = []
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @computed_field
    @property
    def recovery_rate(self) -> Optional[float]:
        """oocytes_recovered / total_follicles, as a fraction. None when either count is unknown."""
        if not self.total_follicles or self.oocytes_recovered is None:
            return None
        return round(self.oocytes_recovered / self.total_follicles, 4)
