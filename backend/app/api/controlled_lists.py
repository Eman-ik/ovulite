"""The controlled lists (SRS FR2.12; Phase 4a, migration 045): read by every staff role, kept by administrators and
the laboratory. Breeds (migration 061) are added only on an order's form (app/services/order_spine.py). An entry is never deleted, only made inactive, so the records that name it still read."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.dependencies import LAB_WRITE_ROLES, get_current_user, require_role
from app.database import get_db
from app.schemas.rules import Written
from app.models.controlled_list import ControlledListItem
from app.models.user import User
from app.services import one_history

router = APIRouter()
ListName = Literal["culture_medium", "semen_supplier", "breed"]


class ItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    name: Written = Field(..., min_length=1, max_length=120)


class ItemChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Optional[Written] = Field(None, min_length=1, max_length=120)
    active: Optional[bool] = None


class ItemMerge(BaseModel):
    """SRS FR8.16: the entry this one's history is counted with; null takes the link back."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    into_item_id: Optional[int] = None
    reason: Optional[str] = Field(None, max_length=300)


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    item_id: int
    list_name: str
    name: str
    active: bool
    merged_into_id: Optional[int] = None
    merged_reason: Optional[str] = None
    added_for_order_id: Optional[int] = None  # a breed added on that order's form (migration 061)


def _clash(db: Session, user: User, list_name: str, name: str, exclude: Optional[int] = None) -> None:
    query = db.query(ControlledListItem.item_id).filter(
        ControlledListItem.organization_id == user.organization_id, ControlledListItem.list_name == list_name,
        func.lower(ControlledListItem.name) == name.strip().lower())
    if exclude is not None:
        query = query.filter(ControlledListItem.item_id != exclude)
    if query.first() is not None:
        raise HTTPException(status_code=409, detail=f"'{name.strip()}' is already on the list.")


@router.get("/{list_name}", response_model=list[ItemOut])
def list_items(list_name: ListName, include_inactive: bool = False, db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    query = db.query(ControlledListItem).filter(ControlledListItem.organization_id == user.organization_id,
                                                ControlledListItem.list_name == list_name)
    if not include_inactive:
        query = query.filter(ControlledListItem.active.is_(True))
    return query.order_by(func.lower(ControlledListItem.name)).all()


@router.post("/{list_name}", response_model=ItemOut, status_code=status.HTTP_201_CREATED)
def add_item(list_name: ListName, payload: ItemIn, db: Session = Depends(get_db),
             user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    if list_name == "breed":  # owner, 10 December (DEC-172): a new breed is one a client brings, named on its order
        raise HTTPException(status_code=422, detail="A new breed is added on the order of the client who brings it "
                                                    "(Client orders, + New breed).")
    _clash(db, user, list_name, payload.name)
    item = ControlledListItem(organization_id=user.organization_id, list_name=list_name, name=payload.name.strip())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{list_name}/{item_id}", response_model=ItemOut)
def change_item(list_name: ListName, item_id: int, payload: ItemChange, db: Session = Depends(get_db),
                user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    item = db.query(ControlledListItem).filter(ControlledListItem.item_id == item_id,
                                               ControlledListItem.organization_id == user.organization_id,
                                               ControlledListItem.list_name == list_name).first()
    if item is None:
        raise HTTPException(status_code=404, detail="Not on that list")
    if payload.name is not None:
        _clash(db, user, list_name, payload.name, exclude=item.item_id)
        item.name = payload.name.strip()
    if "active" in payload.model_fields_set:
        if payload.active is None:
            raise HTTPException(status_code=422, detail="'active' is true or false.")
        item.active = payload.active
    db.commit()
    db.refresh(item)
    return item


@router.post("/{list_name}/{item_id}/merge", response_model=ItemOut)
def merge_item(list_name: ListName, item_id: int, payload: ItemMerge, db: Session = Depends(get_db),
               user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    """SRS FR8.16: merged media lots keep one history: this entry's records are counted with another's. Audited."""
    item = db.query(ControlledListItem).filter(ControlledListItem.item_id == item_id,
                                               ControlledListItem.organization_id == user.organization_id,
                                               ControlledListItem.list_name == list_name).first()
    if item is None:
        raise HTTPException(status_code=404, detail="Not on that list")
    one_history.merge_item(db, item, payload.into_item_id, payload.reason)
    db.commit()
    db.refresh(item)
    return item
