"""Pydantic schemas for IVF Batch CRUD operations."""

from decimal import Decimal
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, computed_field, model_validator, ConfigDict

from app.schemas.rules import Count, RecordDate
from app.services import semen
from app.services.semen import SortedSex


class IVFBatchFields(BaseModel):
    opu_id: int
    sire_id: Optional[int] = None
    ivf_date: Optional[date] = None
    oocytes_used: Optional[int] = None
    mature_oocytes: Optional[int] = None
    cleaved_embryos: Optional[int] = None
    blastocysts: Optional[int] = None
    degenerated_embryos: Optional[int] = None
    culture_media: Optional[str] = None
    embryologist_id: Optional[int] = None
    # SRS FR2.12 (migration 045): the laboratory or site that performed it.
    laboratory_id: Optional[int] = None
    ivm_batch_id: Optional[int] = None
    semen_type: Optional[Literal["Conventional", "Sexed"]] = None
    sorted_sex: Optional[SortedSex] = None  # SRS FR3.3, DR-7 (migration 047)
    semen_batch: Optional[str] = None
    sperm_concentration: Optional[str] = None
    fertilization_medium: Optional[str] = None
    fertilization_hours: Optional[Decimal] = Field(default=None, ge=0, le=96)
    notes: Optional[str] = None
    # The client order line it serves (migration 061, optional); a new batch takes its OPU session's when it names none.
    order_line_id: Optional[int] = None


class IVFBatchBase(IVFBatchFields):
    """The rules a new record meets. Responses use the fields alone (PLAN 2.6, like ETTransferFields): a stored
    row that breaks a rule written later must still be readable, not turn its list into a server error."""

    ivf_date: Optional[RecordDate] = None
    oocytes_used: Optional[Count] = None
    mature_oocytes: Optional[Count] = None
    cleaved_embryos: Optional[Count] = None
    blastocysts: Optional[Count] = None
    degenerated_embryos: Optional[Count] = None

    @model_validator(mode="after")
    def _sorted_sex(self) -> "IVFBatchBase":
        semen.check(self.semen_type, self.sorted_sex)  # FR3.3, DR-7
        return self

    @model_validator(mode="after")
    def validate_counts(self) -> "IVFBatchBase":
        if (
            self.oocytes_used is not None
            and self.mature_oocytes is not None
            and self.mature_oocytes > self.oocytes_used
        ):
            raise ValueError("mature_oocytes cannot exceed oocytes_used")
        if (
            self.oocytes_used is not None
            and self.cleaved_embryos is not None
            and self.cleaved_embryos > self.oocytes_used
        ):
            raise ValueError("cleaved_embryos cannot exceed oocytes_used")
        if (
            self.cleaved_embryos is not None
            and self.blastocysts is not None
            and self.blastocysts > self.cleaved_embryos
        ):
            raise ValueError("blastocysts cannot exceed cleaved_embryos")
        return self


class IVFBatchCreate(IVFBatchBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)


class IVFBatchUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    opu_id: Optional[int] = None
    sire_id: Optional[int] = None
    ivf_date: Optional[date] = None
    oocytes_used: Optional[int] = None
    mature_oocytes: Optional[int] = None
    cleaved_embryos: Optional[int] = None
    blastocysts: Optional[int] = None
    degenerated_embryos: Optional[int] = None
    culture_media: Optional[str] = None
    embryologist_id: Optional[int] = None
    # SRS FR2.12 (migration 045): the laboratory or site that performed it.
    laboratory_id: Optional[int] = None
    ivm_batch_id: Optional[int] = None
    semen_type: Optional[Literal["Conventional", "Sexed"]] = None
    sorted_sex: Optional[SortedSex] = None  # SRS FR3.3, DR-7 (migration 047)
    semen_batch: Optional[str] = None
    sperm_concentration: Optional[str] = None
    fertilization_medium: Optional[str] = None
    fertilization_hours: Optional[Decimal] = Field(default=None, ge=0, le=96)
    notes: Optional[str] = None
    order_line_id: Optional[int] = None


class IVFBatchResponse(IVFBatchFields):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    ivf_batch_id: int
    opu_donor_tag: Optional[str] = None
    opu_date: Optional[date] = None
    sire_name: Optional[str] = None
    embryologist_name: Optional[str] = None
    order_label: Optional[str] = None  # "CO-2026-05, line 1"
    order_id: Optional[int] = None  # that line's order
    # SRS FR2.49, REL-10 (Phase 4b): the rules a stored record breaks; listed and counted all the same.
    data_issues: list[str] = []
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @computed_field
    @property
    def cleavage_rate(self) -> Optional[float]:
        """cleaved_embryos / oocytes_used. None when either count is unknown."""
        if not self.oocytes_used or self.cleaved_embryos is None:
            return None
        return round(self.cleaved_embryos / self.oocytes_used, 4)

    @computed_field
    @property
    def blastocyst_rate(self) -> Optional[float]:
        """blastocysts / oocytes_used. None when either count is unknown."""
        if not self.oocytes_used or self.blastocysts is None:
            return None
        return round(self.blastocysts / self.oocytes_used, 4)
