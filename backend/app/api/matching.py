"""Embryo-recipient matching (SRS Module 11, UC-12; migration 056, DEC-152): the rules are in app/services/matching.py."""
from datetime import date, datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import MATCH_ROLES, require_role
from app.database import get_db
from app.models.embryo import Embryo
from app.models.match_recommendation import MatchRecommendation
from app.models.recipient import Recipient
from app.models.user import User
from app.schemas.rules import RecordDate, WithinAYear
from app.models.client_order import ClientOrder
from app.services import matching, order_recipients

router = APIRouter()


class Availability(BaseModel):
    available: bool
    demonstration: bool = False  # ranked by the demonstration's model, not the served one (DEC-157)
    reason: str
    roc_auc: Optional[float] = None
    shortlist: int = matching.SHORTLIST
    evaluation_days: int = matching.EVALUATION_DAYS
    farms: list[str] = []
    breeds: list[str] = []


class EmbryoChoice(BaseModel):
    embryo_id: int
    label: str
    status: Optional[str] = None


class OrderForMatching(BaseModel):
    """What Matching opens with for a client order (DEC-184): its embryos, its recipient breed, the recipients evaluated
    for it."""
    order_id: int
    code: str
    status: str
    recipient_breed: Optional[str] = None
    embryo_ids: list[int]
    recipient_ids: list[int]


class Candidates(BaseModel):
    eligible: list[dict[str, Any]]
    left_out: list[dict[str, Any]]


class RecommendationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    embryo_id: int
    planned_for: WithinAYear
    estrus_date: Optional[RecordDate] = None  # the group's observed heat, for the estimate's heat day
    farm: Optional[str] = Field(None, max_length=200)
    breed: Optional[str] = Field(None, max_length=100)
    bcs_min: Optional[float] = Field(None, ge=1, le=5)
    bcs_max: Optional[float] = Field(None, ge=1, le=5)
    recipient_ids: Optional[list[int]] = Field(None, min_length=1, max_length=1000)
    shortlist: int = Field(matching.SHORTLIST, ge=1, le=matching.MOST_SHORTLISTED)


class ChoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipient_id: Optional[int] = None  # none of them
    reason: Optional[str] = Field(None, max_length=2000)


class RecommendationOut(BaseModel):
    recommendation_id: int
    embryo_id: int
    embryo: Optional[str] = None
    planned_for: date
    filters: dict[str, Any]
    pool_size: int
    left_out: list[dict[str, Any]]
    ranked: list[dict[str, Any]]
    limitations: list[str]
    model_version: Optional[str] = None
    created_at: datetime
    created_by: Optional[str] = None
    status: str
    chosen_recipient_id: Optional[int] = None
    chosen_tag: Optional[str] = None
    chosen_rank: Optional[int] = None
    choice_reason: Optional[str] = None
    decided_by: Optional[str] = None
    decided_at: Optional[datetime] = None
    next_step: str = "Nothing was planned or recorded. Plan the transfer, or record it once it is done (FR11.10)."


def _name(db: Session, user_id: Optional[int]) -> Optional[str]:
    user = db.get(User, user_id) if user_id else None
    return (user.full_name or user.username) if user else None


def _out(db: Session, row: MatchRecommendation) -> RecommendationOut:
    embryo = db.get(Embryo, row.embryo_id)
    chosen = db.get(Recipient, row.chosen_recipient_id) if row.chosen_recipient_id else None
    return RecommendationOut(
        recommendation_id=row.recommendation_id, embryo_id=row.embryo_id, embryo=matching.embryo_label(embryo) if embryo else None,
        planned_for=row.planned_for, filters=row.filters, pool_size=row.pool_size, left_out=row.left_out, ranked=row.ranked,
        limitations=matching.limitations(row), model_version=row.model_version, created_at=row.created_at, created_by=_name(db, row.created_by_user_id),
        status=row.status, chosen_recipient_id=row.chosen_recipient_id, chosen_tag=chosen.tag_id if chosen else None, chosen_rank=row.chosen_rank,
        choice_reason=row.choice_reason, decided_by=_name(db, row.decided_by_user_id), decided_at=row.decided_at)


@router.get("/status", response_model=Availability)
def matching_status(db: Session = Depends(get_db), current_user: User = Depends(require_role(*MATCH_ROLES))) -> Availability:
    """Whether recipients may be ranked, and why not (FR11.12); the farms and breeds to filter by."""
    return Availability(**matching.ranking()[1], **matching.filters_offered(db, current_user.organization_id))


@router.get("/embryos", response_model=list[EmbryoChoice])
def matching_embryos(order_id: Optional[int] = Query(None, ge=1, le=2_147_483_647), db: Session = Depends(get_db),
                     current_user: User = Depends(require_role(*MATCH_ROLES))) -> list[dict]:
    """The embryos that can be matched; with `order_id`, only that order's (DEC-184)."""
    rows = matching.embryos(db, current_user.organization_id)
    if order_id is None:
        return rows
    mine = set(order_recipients.for_matching(db, _order(db, order_id, current_user))["embryo_ids"])
    return [r for r in rows if r["embryo_id"] in mine]


def _order(db: Session, order_id: int, user: User) -> ClientOrder:
    order = db.query(ClientOrder).filter(ClientOrder.order_id == order_id,
                                         ClientOrder.organization_id == user.organization_id).first()
    if order is None:
        raise HTTPException(404, "Order not found in your organization")
    return order


@router.get("/order/{order_id}", response_model=OrderForMatching)
def matching_order(order_id: int, db: Session = Depends(get_db),
                   current_user: User = Depends(require_role(*MATCH_ROLES))) -> dict:
    """Matching for a client order (DEC-184): its embryos that can be matched, the recipient breed it asks for, and the
    recipients evaluated for it. The pool and the ranking are Matching's own; nothing here ranks."""
    return order_recipients.for_matching(db, _order(db, order_id, current_user))


@router.get("/candidates", response_model=Candidates)
def matching_candidates(embryo_id: int = Query(..., ge=1, le=2_147_483_647), on_date: date = Query(...), farm: Optional[str] = Query(None, max_length=200),
                        breed: Optional[str] = Query(None, max_length=100), bcs_min: Optional[float] = Query(None, ge=1, le=5),
                        bcs_max: Optional[float] = Query(None, ge=1, le=5),
                        recipient_ids: Optional[list[int]] = Query(None, max_length=1000), db: Session = Depends(get_db),
                        current_user: User = Depends(require_role(*MATCH_ROLES))) -> dict:
    """The eligible recipients that day with what is recorded about each, and who is left out and why. No model is used."""
    if not date(2000, 1, 1) <= on_date <= date(date.today().year + 1, 12, 31):
        raise HTTPException(422, "Choose a day within a year.")
    matching._embryo(db, current_user.organization_id, embryo_id)
    return matching.pool(db, current_user.organization_id, on_date, farm=farm, breed=breed, bcs_min=bcs_min, bcs_max=bcs_max,
                         recipient_ids=recipient_ids)


@router.post("/recommendations", response_model=RecommendationOut, status_code=status.HTTP_201_CREATED)
def make_recommendation(payload: RecommendationCreate, db: Session = Depends(get_db),
                        current_user: User = Depends(require_role(*MATCH_ROLES))) -> RecommendationOut:
    """Rank the eligible recipients for an embryo and keep the shortlist (FR11.8, FR11.11); refused while ranking is not offered."""
    row = matching.recommend(db, current_user, payload.embryo_id, payload.planned_for, k=payload.shortlist, estrus_date=payload.estrus_date,
                             farm=payload.farm, breed=payload.breed, bcs_min=payload.bcs_min, bcs_max=payload.bcs_max, recipient_ids=payload.recipient_ids)
    return _out(db, row)


@router.get("/recommendations", response_model=list[RecommendationOut])
def list_recommendations(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db),
                         current_user: User = Depends(require_role(*MATCH_ROLES))) -> list[RecommendationOut]:
    """The recommendations made, newest first, with what was chosen."""
    rows = (db.query(MatchRecommendation).filter(MatchRecommendation.organization_id == current_user.organization_id)
            .order_by(MatchRecommendation.recommendation_id.desc()).limit(limit).all())
    return [_out(db, r) for r in rows]


@router.post("/recommendations/{recommendation_id}/choice", response_model=RecommendationOut)
def choose(recommendation_id: int, payload: ChoiceIn, db: Session = Depends(get_db),
           current_user: User = Depends(require_role(*MATCH_ROLES))) -> RecommendationOut:
    """The person's choice: the first, another with its reason, or none with its reason (FR11.5, FR11.11). No transfer is recorded."""
    return _out(db, matching.decide(db, current_user, recommendation_id, payload.recipient_id, payload.reason))
