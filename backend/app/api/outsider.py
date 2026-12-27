"""Outsider endpoints (SRS FR7.30–FR7.33, SEC-17, SEC-12; demo critical path item 3, DEC-107).

Separate from every staff endpoint. `/public/results` needs no sign-in; `/viewer/results` is for approved viewers
(prospective clients), and administrators may preview it. Both return only the totals in
app/services/outsider_results.py, through response models that list every field, so nothing else can leak. Both are
rate-limited (app/middleware/rate_limiter.py). `POST /public/inquiries` takes a visitor's question and answers only
that it was received; administrators read it (app/api/consultations.py). `POST /public/track` shows a client their
order's progress by its tracking ID (DEC-191, app/services/order_tracking.py), limited per address like the sign-ins.
"""
import re
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, require_role
from app.auth.signup import signup_open
from app.auth.throttle import note_attempt, refuse_if_throttled
from app.database import get_db
from app.models.controlled_list import ControlledListItem
from app.models.public_inquiry import PublicInquiry
from app.models.user import User
from app.services import mailer, order_tracking, outsider_results, page_visits

public_router = APIRouter()
viewer_router = APIRouter()

MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"


class FirstCheck(BaseModel):
    transfers: int
    with_result: int
    pregnant: Optional[int] = None
    awaiting: int
    lost_to_follow_up: int
    rate_pct: Optional[float] = None
    hidden: bool


class Month(BaseModel):
    month: str
    first_check: FirstCheck
    incomplete: bool


class Group(BaseModel):
    group: str
    first_check: FirstCheck


class Period(BaseModel):
    from_month: str
    to_month: str


class Retained(BaseModel):
    pairs: int
    still_pregnant: Optional[int] = None
    rate_pct: Optional[float] = None
    hidden: bool
    not_pregnant_under_review: Optional[int] = None


class PublicResults(BaseModel):
    as_of: str
    data_through: Optional[str] = None
    period: Optional[Period] = None
    transfers_total: int
    farms_served: int
    first_check: FirstCheck
    monthly: list[Month]
    fresh_or_frozen: list[Group]
    min_group: int
    definitions: dict[str, str]


class Filters(BaseModel):
    breed: Optional[str] = None
    fresh_or_frozen: Optional[str] = None


class ViewerResults(PublicResults):
    filters: Optional[Filters] = None
    breeds: list[str] = []
    retained: Optional[Retained] = None
    losses_recorded: int = 0
    by_breed: list[Group] = []


@public_router.get("/results", response_model=PublicResults)
def public_results(months: int = Query(12, ge=3, le=24, description="Whole months in the trend"),
                   db: Session = Depends(get_db)) -> PublicResults:
    """The programme's results, for anyone, without signing in (FR7.30)."""
    return PublicResults(**outsider_results.public_results(db, months))


@viewer_router.get("/results", response_model=ViewerResults)
def viewer_results(from_month: Optional[str] = Query(None, pattern=MONTH),
                   to_month: Optional[str] = Query(None, pattern=MONTH),
                   breed: Optional[str] = Query(None, max_length=100),
                   fresh_or_frozen: Optional[Literal["Fresh", "Frozen"]] = Query(None),
                   db: Session = Depends(get_db),
                   current_user: User = Depends(require_role("viewer", *ADMIN_ROLES))) -> ViewerResults:
    """Everything on the public page, plus the retained rate and recorded losses, over whole months, by breed and
    fresh or frozen (FR7.31)."""
    return ViewerResults(**outsider_results.viewer_results(db, from_month, to_month, breed, fresh_or_frozen))


class Visit(BaseModel):
    model_config = ConfigDict(extra="forbid")  # nothing but the page is accepted (SEC-14, BR7.34)
    page: Literal["home", "results", "login", "signup"]


@public_router.post("/visit", status_code=204)
def public_visit(payload: Visit, db: Session = Depends(get_db)) -> Response:
    """SRS FR7.34: one more visit to a public page. Only the page and the day are kept: no name, address, browser or
    identifier of the visitor. Rate-limited like the other public routes."""
    page_visits.count(db, payload.page)
    return Response(status_code=204)


# ── A visitor's question, with no account (SRS FR1.25; migration 055, DEC-150) ──

class PublicOptions(BaseModel):
    signup: bool
    password_reset: bool = False  # a reset link can be emailed (FR1.10)


@public_router.get("/options", response_model=PublicOptions)
def public_options() -> PublicOptions:
    """Whether outsiders may make accounts: no, unless the deployment opens it."""
    return PublicOptions(signup=signup_open(), password_reset=mailer.configured())


@public_router.get("/breeds", response_model=list[str])
def public_breeds(db: Session = Depends(get_db)) -> list[str]:
    """The breed list's names, for the Ask us form's choice (owner, 10 December 2026, DEC-178): names only, no record."""
    org_id = outsider_results.organization_id(db)
    if org_id is None:
        return []
    return [n for (n,) in db.query(ControlledListItem.name).filter(ControlledListItem.organization_id == org_id,
                                                                   ControlledListItem.list_name == "breed",
                                                                   ControlledListItem.active.is_(True))
            .order_by(ControlledListItem.name)]


def phone_with_country(value: str) -> str:
    """A number that can be called or messaged, with its country: "0300-1234567" and "+92 300 1234567" are the same."""
    digits = re.sub(r"[\s().-]", "", value.strip())
    if not re.fullmatch(r"(\+|00)?\d{10,15}", digits):
        raise ValueError("Give a phone number we can reach, such as 0300-1234567 or +92 300 1234567")
    if digits.startswith("+"):
        digits = digits[1:]
    elif digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):  # a local number; the programme is in Pakistan
        digits = "92" + digits[1:]
    if not 11 <= len(digits) <= 15 or len(set(digits)) < 4:
        raise ValueError("Give a phone number we can reach, such as 0300-1234567 or +92 300 1234567")
    return "+" + digits


class InquiryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr = Field(max_length=200)
    phone: str = Field(max_length=25)  # its own rule says what to give
    message: str = Field(min_length=5, max_length=2000)
    # A lead (owner, 10 December; DEC-171): the farm is required, the rest helps the administrator before the call.
    farm: str = Field(min_length=2, max_length=120)
    city: Optional[str] = Field(None, max_length=80)
    animals: Optional[Literal["Recipients", "Donors", "Both", "None"]] = None
    animal_count: Optional[int] = Field(None, ge=0, le=100000)
    breed: Optional[str] = Field(None, max_length=80)
    # IVF is a step of an embryo transfer, not a service of its own (owner, 13 December): no longer offered. Messages that
    # chose it before keep it (the column allows it) and their order is an embryo transfer's.
    service: Optional[Literal["Embryo transfer", "Insemination", "Not sure"]] = None
    pregnancies_wanted: Optional[int] = Field(None, ge=1, le=10000)
    website: str = Field("", max_length=200)  # hidden on the page: an automatic sender fills it

    @field_validator("city", "breed", mode="before")
    @classmethod
    def _blank_is_none(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("animals", "service", "animal_count", "pregnancies_wanted", mode="before")
    @classmethod
    def _empty_choice(cls, value):
        return None if value == "" else value

    @field_validator("name", "message", "farm")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if len(value.strip()) < 2:
            raise ValueError("Write a little more")
        return value.strip()

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        return phone_with_country(value)

    @model_validator(mode="after")
    def _none_yet_has_none(self):
        """A visitor with no animals yet has 0 of them (owner, 10 December 2026, DEC-178)."""
        if self.animals == "None":
            self.animal_count = 0
        return self


class InquiryReceived(BaseModel):
    received: bool


@public_router.post("/inquiries", response_model=InquiryReceived, status_code=status.HTTP_201_CREATED)
def ask(payload: InquiryCreate, request: Request, db: Session = Depends(get_db)) -> InquiryReceived:
    """Keep a visitor's question for the administrators. Limited per address, like the sign-ins (FR1.22)."""
    refuse_if_throttled(request, "inquiry")
    note_attempt(request, "inquiry")
    if payload.website.strip():  # an automatic sender: answered alike, nothing kept
        return InquiryReceived(received=True)
    org_id = outsider_results.organization_id(db)
    if org_id is None:
        raise HTTPException(503, "Messages cannot be taken just now.")
    email = str(payload.email).lower()
    sent_again = (db.query(PublicInquiry.inquiry_id)
                  .filter(PublicInquiry.organization_id == org_id, PublicInquiry.email == email, PublicInquiry.message == payload.message,
                          PublicInquiry.created_at >= datetime.now(timezone.utc) - timedelta(minutes=10)).first())
    if sent_again is None:  # the same question pressed twice is kept once (REL-9)
        db.add(PublicInquiry(organization_id=org_id, name=payload.name, email=email, phone=payload.phone, message=payload.message,
                             **payload.model_dump(include={"farm", "city", "animals", "animal_count", "breed", "service",
                                                           "pregnancies_wanted"})))
        db.commit()
    return InquiryReceived(received=True)


# ── A client follows their order (DEC-191) ───────────────────────────────────────────────────────────────────────────

class TrackAsk(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tracking_code: str = Field(min_length=1, max_length=40)


class TrackedStage(BaseModel):
    key: str
    label: str
    state: Literal["done", "now", "waiting", "ended"]
    completed_on: Optional[date] = None
    note: Optional[str] = None
    lines_done: int
    lines: int
    progress: Optional[str] = None  # the order's own count, "1 of 10" (DEC-204)


class TrackedService(BaseModel):
    service: Literal["Embryo transfer", "Insemination"]
    lines: int
    stages: list[TrackedStage]


class TrackedPregnancies(BaseModel):
    ordered: Optional[int] = None
    confirmed: Optional[int] = None
    pregnant_at_first_check: Optional[int] = None
    confirmed_at: Optional[str] = None


class TrackedOrder(BaseModel):
    """Everything the public page may show of an order: each field named, so nothing else can reach it."""
    order_code: Optional[str] = None
    status: str
    ended_on: Optional[date] = None
    order_date: Optional[date] = None
    tracks: list[TrackedService]
    pregnancies: TrackedPregnancies
    last_updated: Optional[date] = None


NOT_FOUND = "No order has this tracking ID. Check it against the message you were sent."


@public_router.post("/track", response_model=TrackedOrder)
def track(payload: TrackAsk, request: Request, db: Session = Depends(get_db)) -> TrackedOrder:
    """An order's progress by its tracking ID, for the client, with no sign-in. Every attempt counts against the
    address (ten a minute, as sign-ins), so IDs cannot be tried one after another; a wrong ID and an unknown one answer
    alike."""
    refuse_if_throttled(request, "track")
    note_attempt(request, "track")
    order = order_tracking.find(db, payload.tracking_code)
    org_id = outsider_results.organization_id(db)
    if order is None or order.organization_id != org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return TrackedOrder.model_validate(order_tracking.for_client(db, order))
