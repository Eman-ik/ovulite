"""Possible reasons for a transfer that did not end in a pregnancy (DEC-205): veterinarians and administrators.

`GET /possible-reasons/` lists every transfer of one kind (not pregnant at the first check, or lost later) with what
stands out on it; `GET /possible-reasons/{transfer_id}` is the panel on a transfer's page. The technician's group is
the administrators' only (DEC-143). The rules are in `app/services/possible_reasons.py`.
"""
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, require_role
from app.database import get_db
from app.models.user import User
from app.services import possible_reasons

router = APIRouter()
READERS = (*ADMIN_ROLES, "veterinarian", "et team")  # the veterinarian reads them; no lab role, no researcher


class Group(BaseModel):
    k: int
    n: int
    rate: Optional[float]
    low: Optional[float]
    high: Optional[float]
    verdict: str


class Item(BaseModel):
    type: str
    key: str
    label: str
    value: Optional[str]
    group: Optional[Group] = None


class Fact(BaseModel):
    key: str
    label: str
    value: Optional[str]
    group: Optional[Group]


class Base(BaseModel):
    k: int
    n: int
    rate: Optional[float]
    groups_compared: int
    groups_worse: int
    by_chance: float


class Quiet(BaseModel):
    count: int
    of: int


class TransferReasons(BaseModel):
    transfer_id: int
    et_label: str
    kind: Optional[str]
    kind_text: Optional[str]
    lost_as: Optional[str]
    items: list[Item]
    facts: list[Fact]
    missing: list[str]
    grade: Optional[int]
    base: Optional[Base]
    quiet: Optional[Quiet]


class ListedItem(BaseModel):
    type: str
    key: str
    label: str
    value: Optional[str]


class ListedTransfer(BaseModel):
    transfer_id: int
    et_label: str
    et_date: Optional[date]
    farm: Optional[str]
    recipient: Optional[str]
    embryo: Optional[str]
    lost_as: Optional[str]
    missing: list[str]
    items: list[ListedItem]


class WorseGroup(BaseModel):
    key: str
    label: str
    value: str
    transfers: int
    review: bool
    group: Group


class ReasonsList(BaseModel):
    kind: str
    kind_text: str
    base: Base
    total: int
    rules: int
    quiet: int
    worse: list[WorseGroup]
    farms: list[str]
    transfers: list[ListedTransfer]


def _admin(user: User) -> bool:
    return user.role in ADMIN_ROLES


@router.get("/", response_model=ReasonsList)
def list_reasons(
    kind: Literal["open", "lost"] = Query("open"),
    stands_out: Optional[str] = Query(None, max_length=300),
    farm: Optional[str] = Query(None, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_role(*READERS)),
):
    return possible_reasons.listing(db, user.organization_id, _admin(user), kind, stands_out, farm)


@router.get("/{transfer_id}", response_model=TransferReasons)
def transfer_reasons(transfer_id: int, db: Session = Depends(get_db), user: User = Depends(require_role(*READERS))):
    return possible_reasons.for_transfer(db, user.organization_id, transfer_id, _admin(user))
