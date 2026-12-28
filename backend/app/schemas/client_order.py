"""Client orders, their lines and their progress (SRS FR2.53 to FR2.58; migrations 025 and 034; DEC-108).

Request models carry the rules and refuse unknown fields; response models carry none (a stored row that breaks a
later rule must still be readable). The order's terms are blank for anyone but an administrator (FR2.58).
"""
import datetime as dt
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.rules import RecordDate, Written

from app.services import semen
from app.services.record_dates import check_record_date
from app.services.semen import SortedSex

Supplier = Literal["Client", "Programme"]
Basis = Literal["First check", "Second check", "Days after"]
OrderStatus = Literal["New", "In progress", "Completed", "Closed", "Cancelled"]
Purpose = Literal["Embryo transfer", "Insemination"]
SemenType = Literal["Conventional", "Sexed"]
Breed = Optional[str]
MAX_ANIMALS = 50  # the animals one order names, of each kind


def _storage(value: Optional[int]) -> Optional[int]:
    """Owner, 10 December (migration 061): 0 months (the embryos are not frozen) or 6 to 36 months."""
    if value is not None and value != 0 and not 6 <= value <= 36:
        raise ValueError("Storage is 0 months (the embryos are not frozen) or 6 to 36 months")
    return value


def _planned_day(value: Optional[date]) -> Optional[date]:
    """DEC-173: a planned day may be ahead, but not before 2000 nor more than a year ahead (a typing mistake)."""
    if value is not None and (value.year < 2000 or value > dt.date.today() + dt.timedelta(days=366)):
        raise ValueError("The planned day is from 2000 to a year from today")
    return value


def _names(values: list[str], what: str) -> list[str]:
    cleaned = [v.strip() for v in values]
    if len({v.lower() for v in cleaned}) != len(cleaned):
        raise ValueError(f"A {what} is named twice")
    return cleaned


class ClientOrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: int
    order_date: Optional[date] = None
    pregnancies_ordered: int = Field(ge=1, le=10000)  # DEC-182: a new order says how many, at least one
    delivered_definition: Optional[str] = Field(None, max_length=500)
    delivered_basis: Optional[Basis] = None
    delivered_min_days: Optional[int] = Field(None, ge=1, le=300)
    donor_supplied_by: Optional[Supplier] = None
    semen_supplied_by: Optional[Supplier] = None
    recipients_supplied_by: Optional[Supplier] = None
    terms_recorded: Optional[str] = Field(None, max_length=20000)
    notes: Optional[str] = Field(None, max_length=5000)
    # SRS FR3.18 (migration 061): the months the client's embryos are stored; 0: they are not frozen. 6 by default.
    storage_months: Optional[int] = 6
    donor_breed: Breed = Field(None, max_length=100)
    sire_breed: Breed = Field(None, max_length=100)
    recipient_breed: Breed = Field(None, max_length=100)
    # Set up with a new order only (app/services/order_spine.py); an edit changes lines and animals on their own.
    purpose: Optional[Purpose] = None
    new_breeds: list[Written] = Field(default_factory=list, max_length=6)
    client_farm: Optional[str] = Field(None, max_length=200)
    client_donors: list[Written] = Field(default_factory=list, max_length=MAX_ANIMALS)
    client_sires: list[Written] = Field(default_factory=list, max_length=MAX_ANIMALS)
    client_recipients: list[Written] = Field(default_factory=list, max_length=MAX_ANIMALS)

    @field_validator("storage_months")
    @classmethod
    def _storage_months(cls, value: Optional[int]) -> Optional[int]:
        return _storage(value)

    @field_validator("new_breeds")
    @classmethod
    def _new_breeds(cls, value: list[str]) -> list[str]:
        if any(len(v.strip()) > 100 for v in value):
            raise ValueError("A breed is at most 100 characters")
        return _names(value, "breed")

    @field_validator("client_donors", "client_recipients")
    @classmethod
    def _tags(cls, value: list[str]) -> list[str]:
        if any(len(v.strip()) > 50 for v in value):
            raise ValueError("A tag is at most 50 characters")
        return _names(value, "tag")

    @field_validator("client_sires")
    @classmethod
    def _sire_names(cls, value: list[str]) -> list[str]:
        if any(len(v.strip()) > 200 for v in value):
            raise ValueError("A sire's name is at most 200 characters")
        return _names(value, "sire")

    @model_validator(mode="after")
    def _supplied(self):
        for animals, supplier, what in ((self.client_donors, self.donor_supplied_by, "donors"),
                                        (self.client_sires, self.semen_supplied_by, "sires"),
                                        (self.client_recipients, self.recipients_supplied_by, "recipients")):
            if animals and supplier != "Client":
                raise ValueError(f"The client's {what} are named only when the client supplies them")
        return self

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


class EmbryoFate(BaseModel):
    """One embryo of an order that ends (DEC-182): kept in the bank (frozen, never thawed) or discarded."""
    model_config = ConfigDict(extra="forbid")

    embryo_id: int = Field(ge=1)
    fate: Literal["Keep", "Discard"]


class ClientOrderUpdate(BaseModel):
    """Every field optional; a state change follows SRS §3.12.9 (checked by the route). The code is the server's."""
    model_config = ConfigDict(extra="forbid")

    order_date: Optional[date] = None
    pregnancies_ordered: Optional[int] = Field(None, ge=1, le=10000)  # DEC-182: at least one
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
    # DEC-182: why an order is Closed, partly delivered; and, when it is Cancelled or Closed, each of its embryos still
    # in the programme decided (order_ending).
    close_reason: Optional[str] = Field(None, min_length=3, max_length=500)
    embryo_fates: Optional[list["EmbryoFate"]] = Field(None, max_length=1000)
    # A started order's plan, moved (DEC-173); the order is started with POST /orders/{id}/start.
    planned_start_on: Optional[date] = None
    assigned_to_id: Optional[int] = None
    storage_months: Optional[int] = None

    @field_validator("planned_start_on")
    @classmethod
    def _planned(cls, value: Optional[date]) -> Optional[date]:
        return _planned_day(value)
    donor_breed: Breed = Field(None, max_length=100)
    sire_breed: Breed = Field(None, max_length=100)
    recipient_breed: Breed = Field(None, max_length=100)
    new_breeds: list[Written] = Field(default_factory=list, max_length=6)

    @field_validator("storage_months")
    @classmethod
    def _storage_months(cls, value: Optional[int]) -> Optional[int]:
        return _storage(value)


class OrderStart(BaseModel):
    """Starting a New order (DEC-173): the day its first work is planned and, if chosen, whom it is for."""
    model_config = ConfigDict(extra="forbid")
    planned_start_on: date
    assigned_to_id: Optional[int] = None

    @field_validator("planned_start_on")
    @classmethod
    def _planned(cls, value: date) -> date:
        return _planned_day(value)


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


MAX_HANDOVER = 200  # the pregnancies one handover records


class DeliveryCreate(BaseModel):
    """A handover (DEC-175): the order's confirmed pregnancies handed to the client on one day."""
    model_config = ConfigDict(extra="forbid")
    transfer_ids: list[int] = Field(default_factory=list, max_length=MAX_HANDOVER)
    cycle_ids: list[int] = Field(default_factory=list, max_length=MAX_HANDOVER)
    delivered_on: RecordDate
    note: Optional[Written] = Field(None, max_length=2000)

    @model_validator(mode="after")
    def _something(self):
        if not self.transfer_ids and not self.cycle_ids:
            raise ValueError("Choose the confirmed pregnancies handed over")
        if len(set(self.transfer_ids)) != len(self.transfer_ids) or len(set(self.cycle_ids)) != len(self.cycle_ids):
            raise ValueError("A pregnancy is named twice")
        return self


class DeliveryVoid(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Written = Field(..., max_length=500)


class ShortfallChoice(BaseModel):
    """How a shortfall is made up (DEC-176): the order's frozen embryos, or another OPU on its day, for a person."""
    model_config = ConfigDict(extra="forbid")
    plan: Literal["Frozen embryos", "Another OPU"]
    opu_on: Optional[date] = None
    for_id: Optional[int] = None

    @field_validator("opu_on")
    @classmethod
    def _opu_day(cls, value: Optional[date]) -> Optional[date]:
        return _planned_day(value)

    @model_validator(mode="after")
    def _opu_needs_day(self):
        if self.plan == "Another OPU" and self.opu_on is None:
            raise ValueError("Give the day of the new OPU")
        if self.plan == "Frozen embryos" and (self.opu_on is not None or self.for_id is not None):
            raise ValueError("A day and a person are given only for another OPU")
        return self


class LeftoverDiscard(BaseModel):
    """The embryos left over without storage that the laboratory discards, as the order showed them (DEC-176)."""
    model_config = ConfigDict(extra="forbid")
    embryo_ids: list[int] = Field(..., min_length=1, max_length=MAX_HANDOVER)


TOLD_WAYS = ("WhatsApp", "Email", "Phone call", "In person")
TOLD_TEXT_LIMIT = 2000


class ClientTold(BaseModel):
    """An administrator told the client of the embryos left over without storage: how, and the words sent (DEC-187)."""
    model_config = ConfigDict(extra="forbid")
    way: Literal["WhatsApp", "Email", "Phone call", "In person"]
    text: Written = Field(..., max_length=TOLD_TEXT_LIMIT)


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
    # DEC-175: what is still awaited, split: no result yet, or pregnant with the confirming check still to come.
    awaiting_result: int = 0
    awaiting_confirmation: int = 0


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
    delivery_id: Optional[int] = None  # DEC-175: the handover that gave this pregnancy to the client, if any
    handed_over_on: Optional[dt.date] = None


class Delivery(BaseModel):
    """A handover of one confirmed pregnancy to the client (DEC-175)."""
    delivery_id: int
    order_id: int
    kind: Literal["transfer", "insemination"]
    record_id: int
    label: str
    delivered_on: date
    note: Optional[str]
    recorded_by: Optional[str]
    created_at: Optional[datetime]


class OrderEvent(BaseModel):
    """One event of an order's history (DEC-175): from its records, with who recorded it from the audit trail."""
    on: Optional[date]  # null: the record carries no date; listed last, never estimated
    kind: str
    what: str
    detail: Optional[str]
    who: Optional[str]
    link: Optional[str]


class OrderStep(BaseModel):
    """One step of a line (DEC-189): done, now, waiting or ended (the records end it with nothing to go on)."""
    key: str
    label: str
    state: Literal["done", "now", "waiting", "ended"]
    on: Optional[date] = None
    who: Optional[str] = None
    detail: Optional[str] = None


class LineSteps(BaseModel):
    line_id: int
    line_number: Optional[int] = None
    steps: list[OrderStep]


class OrderSteps(BaseModel):
    """Where each line of the order stands, from its records (DEC-189)."""
    order_id: int
    lines: list[LineSteps]


class OrderHistory(BaseModel):
    order_id: int
    events: list[OrderEvent]


class Shortfall(BaseModel):
    """DEC-176: the pregnancies the order's running work cannot give, and how they are being made up."""
    short: int
    ordered: int
    on_the_way: int
    ready: int
    planned: int = 0  # DEC-202: reserved by an open planned transfer, on their way
    frozen: int
    client_frozen: int = 0  # DEC-201: the client's own, held by no order, that can make it up too
    first_frozen_id: Optional[int]
    laboratory_busy: bool
    ended_rounds: int = 0  # DEC-180: OPU sessions and IVF batches that ended with nothing to go on
    plan: Optional[Literal["Frozen embryos", "Another OPU", "Another insemination"]]
    another_opu_on: Optional[date]
    needs_choice: bool


class LeftoverEmbryo(BaseModel):
    embryo_id: int
    since: date
    status: str


class Leftover(BaseModel):
    """DEC-176: on an order without storage, the embryos left over after the transfer, and telling the client."""
    embryos: list[LeftoverEmbryo]
    to_tell: int
    since: Optional[date]
    told_on: Optional[date]
    told_by: Optional[str]
    told_way: Optional[str] = None
    told_text: Optional[str] = None  # administrators only (DEC-187)
    message: Optional[str]
    client_phone: Optional[str]  # administrators only
    client_email: Optional[str]


class FollowUp(BaseModel):
    shortfall: Optional[Shortfall]
    leftover: Optional[Leftover]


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
    handed_over: int = 0
    embryos_in_storage: int
    differences: int


class OrderProgress(ProgressCounts):
    definition: Optional[str]
    definition_missing: Optional[str]
    ordered: Optional[int]
    still_to_deliver: Optional[int]
    beyond_order: Optional[int] = None  # DEC-206: confirmed beyond the number ordered
    handed_not_confirmed: list[str] = []  # DEC-206: handed over, no longer confirmed by its checks
    handed_over: int = 0
    deliveries: list[Delivery] = []
    embryos_in_storage: list[StoredEmbryo]
    differences: list[Difference]


class OrderFields(BaseModel):
    order_id: int
    code: Optional[str]
    tracking_code: Optional[str] = None  # DEC-191: for administrators only; None for others
    client_id: int
    client_name: Optional[str]
    order_date: Optional[date]
    pregnancies_ordered: Optional[int]
    delivered_definition: Optional[str]
    delivered_basis: Optional[str]
    delivered_min_days: Optional[int]
    storage_months: Optional[int] = None
    donor_breed: Optional[str] = None
    sire_breed: Optional[str] = None
    recipient_breed: Optional[str] = None
    planned_start_on: Optional[date] = None  # DEC-173: the first work's planned day, and whom it is for
    assigned_to_id: Optional[int] = None
    assigned_to_name: Optional[str] = None
    started_at: Optional[datetime] = None
    shortfall_plan: Optional[str] = None  # DEC-176
    another_opu_on: Optional[date] = None
    another_opu_for_id: Optional[int] = None
    leftover_told_on: Optional[date] = None
    first_work: Literal["OPU", "Insemination"] = "OPU"
    donor_supplied_by: Optional[str]
    semen_supplied_by: Optional[str]
    recipients_supplied_by: Optional[str]
    status: str
    status_recorded: Optional[str]
    cancel_reason: Optional[str]
    close_reason: Optional[str] = None  # DEC-182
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


class OrderNextStep(BaseModel):
    """What the order waits for now and whose it is (DEC-203); `others` counts its other open steps."""
    title: str
    who: str
    state: Literal["overdue", "due", "to schedule", "upcoming"]
    due_on: Optional[date] = None
    days_late: Optional[int] = None
    others: int = 0


class OrderSummary(OrderFields):
    progress: ProgressSummary
    next_step: Optional[OrderNextStep] = None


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


class OpenEmbryo(BaseModel):
    """An embryo of the order still in the programme, decided when the order is Cancelled or Closed (DEC-182)."""
    embryo_id: int
    status: str
    frozen: bool
    planned: bool
    straw_label: Optional[str] = None
    fates: list[str]


class PreparedEvaluation(BaseModel):
    evaluation_id: int
    evaluated_on: date
    eligibility: Optional[str] = None
    cl_mm: Optional[float] = None
    bcs: Optional[float] = None


class PreparedPlan(BaseModel):
    planned_id: int
    planned_on: date
    embryo_id: int
    status: str
    transfer_id: Optional[int] = None


class OrderRecipient(BaseModel):
    """A recipient prepared for the order (DEC-184): her latest evaluation for it, her plan with one of its embryos."""
    recipient_id: int
    tag: Optional[str] = None
    breed: Optional[str] = None
    farm: Optional[str] = None
    evaluation: Optional[PreparedEvaluation] = None
    plan: Optional[PreparedPlan] = None


class OrderEmbryo(BaseModel):
    """One embryo of the order and where it is now (DEC-204, ``order_embryos.of_order()``)."""
    embryo_id: int
    code: Optional[str] = None
    order_line_id: Optional[int] = None
    status: Optional[str] = None
    stage: Optional[int] = None
    grade: Optional[int] = None
    made_on: Optional[date] = None
    freezing_date: Optional[date] = None
    thawed_on: Optional[date] = None
    thaw_survived: Optional[bool] = None
    location: Optional[str] = None
    discarded_reason: Optional[str] = None
    released_on: Optional[date] = None
    transfer_id: Optional[int] = None
    transfer_label: Optional[str] = None
    transferred_on: Optional[date] = None


class OrderDetail(OrderFields):
    progress: OrderProgress
    lines: list[OrderLineDetail]
    follow_up: Optional[FollowUp] = None
    open_embryos: list[OpenEmbryo] = []  # administrators only (DEC-182)
    recipients: list[OrderRecipient] = []  # prepared for it (DEC-184)
    embryos: list[OrderEmbryo] = []  # every embryo of the order and where it is now (DEC-204)
