"""The review queue (SRS FR2.48, UC-31; migration 032, DEC-104).

Veterinarians and administrators read the queue and record the vet team's answer; only an administrator closes a flag,
recording the action taken (or that it is not an issue, and why). An administrator's answer closes the flag at once
(DEC-170). Nothing changes any other record.
"""
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, ET_WRITE_ROLES, require_role
from app.database import get_db
from app.schemas.rules import Written
from app.models.et_transfer import ETTransfer
from app.models.review_flag import ReviewFlag
from app.models.user import User
from app.services import review_flags

router = APIRouter()

from app.services.review_flags import KIND_TEXT  # noqa: E402  (moved there, Phase 5b)


class FlagAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    answer: Written = Field(min_length=1, max_length=4000)


class FlagClose(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action_taken: Written = Field(min_length=1, max_length=4000)
    not_an_issue: bool = False


class FlagResponse(BaseModel):
    flag_id: int
    record_type: str
    # The record a flag not on a transfer concerns: its id (a sire, donor, recipient, client or report line), or
    # the dataset's key where it is not a record (a treatment cycle, a lab sheet).
    record_key: Optional[str] = None
    transfer_id: Optional[int] = None
    et_number: Optional[int] = None
    kind: str
    kind_text: str
    detail: Optional[str] = None
    status: str
    created_at: datetime
    answer: Optional[str] = None
    answered_by: Optional[str] = None
    answered_at: Optional[datetime] = None
    action_taken: Optional[str] = None
    not_an_issue: bool = False
    closed_by: Optional[str] = None
    closed_at: Optional[datetime] = None


class FlagList(BaseModel):
    items: list[FlagResponse]
    total: int
    open_count: int
    answered_count: int
    closed_count: int


def _responses(db: Session, flags: list[ReviewFlag]) -> list[FlagResponse]:
    user_ids = {i for f in flags for i in (f.answered_by_user_id, f.closed_by_user_id) if i}
    names = {u.user_id: (u.full_name or u.username) for u in db.query(User).filter(User.user_id.in_(user_ids))} \
        if user_ids else {}
    transfer_ids = {f.transfer_id for f in flags if f.transfer_id}
    et_numbers = dict(db.query(ETTransfer.transfer_id, ETTransfer.et_number)
                      .filter(ETTransfer.transfer_id.in_(transfer_ids))) if transfer_ids else {}
    return [FlagResponse(
        flag_id=f.flag_id, record_type=f.record_type, record_key=f.record_key, transfer_id=f.transfer_id,
        et_number=et_numbers.get(f.transfer_id),
        kind=f.kind, kind_text=KIND_TEXT.get(f.kind, f.kind.replace("_", " ")), detail=f.detail, status=f.status,
        created_at=f.created_at, answer=f.answer, answered_by=names.get(f.answered_by_user_id),
        answered_at=f.answered_at, action_taken=f.action_taken, not_an_issue=f.not_an_issue,
        closed_by=names.get(f.closed_by_user_id), closed_at=f.closed_at) for f in flags]


@router.get("/", response_model=FlagList)
def list_flags(status: Optional[Literal["Open", "Answered", "Closed"]] = Query(None),
               transfer_id: Optional[int] = Query(None), kind: Optional[str] = Query(None),
               record_type: Optional[str] = Query(None, max_length=30),
               record_key: Optional[str] = Query(None, max_length=100),
               limit: int = Query(200, ge=1, le=1000), offset: int = Query(0, ge=0, le=1_000_000),
               db: Session = Depends(get_db),
               current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> FlagList:
    """The review queue: Open first, then Answered, then Closed; filtered by state, transfer or kind."""
    base = db.query(ReviewFlag).filter(ReviewFlag.organization_id == current_user.organization_id)
    if transfer_id is not None:
        base = base.filter(ReviewFlag.transfer_id == transfer_id)
    if kind:
        base = base.filter(ReviewFlag.kind == kind)
    if record_type:  # SRS FR2.48: a record's own questions, shown on its page
        base = base.filter(ReviewFlag.record_type == record_type)
    if record_key is not None:
        base = base.filter(ReviewFlag.record_key == record_key)
    counts = {s: base.filter(ReviewFlag.status == s).count() for s in ("Open", "Answered", "Closed")}
    query = base.filter(ReviewFlag.status == status) if status else base
    order = (ReviewFlag.status == "Closed", ReviewFlag.status == "Answered", ReviewFlag.flag_id)
    flags = query.order_by(*order).offset(offset).limit(limit).all()
    return FlagList(items=_responses(db, flags), total=query.count(), open_count=counts["Open"],
                    answered_count=counts["Answered"], closed_count=counts["Closed"])


@router.post("/{flag_id}/answer", response_model=FlagResponse)
def answer_flag(flag_id: int, payload: FlagAnswer, db: Session = Depends(get_db),
                current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> FlagResponse:
    """Record the vet team's answer (Open → Answered; an administrator's answer closes it, DEC-170). Nothing else changes."""
    flag = review_flags.answer(db, current_user, flag_id, payload.answer)
    db.commit()
    return _responses(db, [flag])[0]


@router.post("/{flag_id}/close", response_model=FlagResponse)
def close_flag(flag_id: int, payload: FlagClose, db: Session = Depends(get_db),
               current_user: User = Depends(require_role(*ADMIN_ROLES))) -> FlagResponse:
    """Close a flag, recording the action taken, or that it is not an issue and why (administrators only)."""
    flag = review_flags.close(db, current_user, flag_id, payload.action_taken, payload.not_an_issue)
    db.commit()
    return _responses(db, [flag])[0]
