"""Client orders, their lines and their progress (SRS FR2.53 to FR2.58; migrations 025 and 034; DEC-108).

Request models carry the rules and refuse unknown fields; response models carry none (a stored row that breaks a
later rule must still be readable). The order's terms are blank for anyone but an administrator (FR2.58).
"""
import datetime as dt
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services import semen
from app.services.record_dates import check_record_date
from app.services.semen import SortedSex

Supplier = Literal["Client", "Programme"]
Basis = Literal["First check", "Second check", "Days after"]
OrderStatus = Literal["New", "In progress", "Completed", "Cancelled"]
Purpose = Literal["Embryo transfer", "Insemination"]
SemenType = Literal["Conventional", "Sexed"]


class ClientOrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: int
    code: Optional[str] = Field(None, max_length=50)
    order_date: Optional[date] = None
    pregnancies_ordered: Optional[int] = Field(None, ge=0, le=10000)
    delivered_definition: Optional[str] = Field(None, max_length=500)
    delivered_basis: Optional[Basis] = None
    delivered_min_days: Optional[int] = Field(None, ge=1, le=300)
    donor_supplied_by: Optional[Supplier] = None
    semen_supplied_by: Optional[Supplier] = None
    recipients_supplied_by: Optional[Supplier] = None
    terms_recorded: Optional[str] = Field(None, max_length=20000)
    notes: Optional[str] = Field(None, max_length=5000)
    # SRS FR3.18 (migration 047): the years the client's embryos are stored, from the order's terms.
    storage_years: Optional[int] = Field(None, ge=1, le=30)

    @field_validator("order_date")
    @classmethod
    def _order_date(cls, value: Optional[date]) -> Optional[date]:
        return check_record_date(value, "The order date")

    @model_validator(mode="after")
    def _definition(self):
        if self.delivered_basis == "Days after" and self.delivered_min_days is None:
            raise ValueError("Give the days after the transfer or insemination at which a pregnancy counts as delivered")
        if self.delivered_basis != "Days after" and self.delivered_min_days is not None:
            raise ValueError("Days after applies only when a pregnancy counts as delivered some days after")
        return self


class ClientOrderUpdate(BaseModel):
    """Every field optional; a state change follows SRS §3.12.9 (checked by the route)."""
    model_config = ConfigDict(extra="forbid")

    code: Optional[str] = Field(None, max_length=50)
    order_date: Optional[date] = None
    pregnancies_ordered: Optional[int] = Field(None, ge=0, le=10000)
    delivered_definition: Optional[str] = Field(None, max_length=500)
    delivered_basis: Optional[Basis] = None
    delivered_min_days: Optional[int] = Field(None, ge=1, le=300)
    donor_supplied_by: Optional[Supplier] = None
    semen_supplied_by: Optional[Supplier] = None
    recipients_supplied_by: Optional[Supplier] = None
    terms_recorded: Optional[str] = Field(None, max_length=20000)
    notes: Optional[str] = Field(None, max_length=5000)
    status: Optional[OrderStatus] = None
    cancel_reason: Optional[str] = Field(None, min_length=3, max_length=500)
    storage_years: Optional[int] = Field(None, ge=1, le=30)


class OrderLineCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_number: Optional[int] = Field(None, ge=1, le=10000)
    purpose: Optional[Purpose] = None
    donor_id: Optional[int] = None
    dam_recorded: Optional[str] = Field(None, max_length=500)
    sire_id: Optional[int] = None
    sire_recorded: Optional[str] = Field(None, max_length=500)
    semen_type: Optional[SemenType] = None
    # SRS FR2.54, DR-7 (migration 047): the sex the semen was sorted to.
    sorted_sex: Optional[SortedSex] = None
    quantity: Optional[int] = Field(None, ge=0, le=10000)
    notes: Optional[str] = Field(None, max_length=5000)

    @model_validator(mode="after")
    def _sorted_sex(self):
        semen.check(self.semen_type, self.sorted_sex)
        return self


class OrderLineUpdate(OrderLineCreate):
    """The same fields, each optional (they all are)."""


class TransferLink(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transfer_id: int


class InseminationLink(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cycle_id: int


# ── Answers ──────────────────────────────────────────────────────────────────────────────────────────────────────────

class ProgressCounts(BaseModel):
    """Computed from the linked transfers and inseminations; ``delivered`` is null without a definition."""
    linked: int
    delivered: Optional[int]
    delivered_then_lost: Optional[int]
    pregnant: int  # only without a definition: recorded pregnant, not counted as delivered
    awaiting: int
    failed: int
    lost: int
    lost_to_follow_up: int
    pregnant_at_first_check: int
    pregnant_at_second_check: int
    ever_pregnant: int


class Difference(BaseModel):
    """A figure the order sheet wrote that the records do not give (FR2.57)."""
    where: str
    figure: str
    reported: int
    computed: Optional[int]


class LinkedRecord(BaseModel):
    kind: Literal["transfer", "insemination"]
    record_id: int
    label: str
    date: Optional[dt.date]  # the field shares the type's name, so the type is named through its module
    state: Literal["delivered", "pregnant", "awaiting", "failed", "lost", "lost_to_follow_up"]
    detail: str
    pregnant_at_first: bool
    pregnant_at_second: bool
    ever_pregnant: bool
    delivered_then_lost: bool


class StoredEmbryo(BaseModel):
    embryo_id: int
    order_line_id: Optional[int]
    stage: Optional[int]
    grade: Optional[int]
    freezing_date: Optional[date]
    storage_end_date: Optional[date]
    past_storage_end: bool
    location: Optional[str]


class ProgressSummary(ProgressCounts):
    definition: Optional[str]
    definition_missing: Optional[str]
    ordered: Optional[int]
    still_to_deliver: Optional[int]
    embryos_in_storage: int
    differences: int


class OrderProgress(ProgressCounts):
    definition: Optional[str]
    definition_missing: Optional[str]
    ordered: Optional[int]
    still_to_deliver: Optional[int]
    embryos_in_storage: list[StoredEmbryo]
    differences: list[Difference]


class OrderFields(BaseModel):
    order_id: int
    code: Optional[str]
    client_id: int
    client_name: Optional[str]
    order_date: Optional[date]
    pregnancies_ordered: Optional[int]
    delivered_definition: Optional[str]
    delivered_basis: Optional[str]
    delivered_min_days: Optional[int]
    storage_years: Optional[int] = None
    donor_supplied_by: Optional[str]
    semen_supplied_by: Optional[str]
    recipients_supplied_by: Optional[str]
    status: str
    status_recorded: Optional[str]
    cancel_reason: Optional[str]
    terms_recorded: Optional[str]  # administrators only (FR2.58); null for everyone else
    reported_first_check: Optional[int]
    reported_second_check: Optional[int]
    reported_remaining: Optional[int]
    notes: Optional[str]
    source_reference: Optional[str]
    line_count: int
    version: int
    created_at: Optional[datetime]
    updated_at: Optional[datetime]


class OrderSummary(OrderFields):
    progress: ProgressSummary


class OrderLineDetail(BaseModel):
    line_id: int
    order_id: int
    code: Optional[str]
    line_number: Optional[int]
    line_type_recorded: Optional[str]
    purpose: Optional[str]
    donor_id: Optional[int]
    donor_tag: Optional[str]
    dam_recorded: Optional[str]
    sire_id: Optional[int]
    sire_name: Optional[str]
    sire_recorded: Optional[str]
    semen_type: Optional[str]
    sorted_sex: Optional[str] = None
    quantity: Optional[int]
    status_recorded: Optional[str]
    reported_pregnancies: Optional[int]
    reported_replacements: Optional[int]
    reported_aborted: Optional[int]
    reported_pending: Optional[int]
    reported_embryos_in_stock: Optional[int]
    et_date_recorded: Optional[date]
    recipient_tag_recorded: Optional[str]
    days_in_pregnancy_recorded: Optional[int]
    client_on_line: Optional[str]
    notes: Optional[str]
    source_reference: Optional[str]
    version: int
    progress: ProgressCounts
    records: list[LinkedRecord]
    embryos_in_storage: int
    differences: list[Difference]


class OrderDetail(OrderFields):
    progress: OrderProgress
    lines: list[OrderLineDetail]
