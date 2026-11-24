"""Outsider endpoints (SRS FR7.30–FR7.33, SEC-17, SEC-12; demo critical path item 3, DEC-107).

Separate from every staff endpoint. `/public/results` needs no sign-in; `/viewer/results` is for approved viewers
(prospective clients), and administrators may preview it. Both return only the totals in
app/services/outsider_results.py, through response models that list every field, so nothing else can leak. Both are
rate-limited (app/middleware/rate_limiter.py).
"""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, require_role
from app.database import get_db
from app.models.user import User
from app.services import outsider_results, page_visits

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
