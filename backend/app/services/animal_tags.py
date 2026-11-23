"""An animal's tag and farm (SRS FR2.1, FR2.7; Phase 4a, migration 045).

* A donor is one per tag and farm (the database's own rule too); a recipient one per tag and farm (since migration 001).
* When a recipient's or donor's tag is changed, the earlier one is kept in `previous_tags`, so a search finds the animal
  by either.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.donor import Donor
from app.models.previous_tag import PreviousTag
from app.models.user import User


def _farm(value: Optional[str]) -> str:
    return (value or "").strip()


def same_farm(column, farm: Optional[str]):
    """The rows whose farm is `farm` as the farms register reads it: any letter case, no spaces around (FR2.33);
    no farm is a blank one."""
    return func.lower(func.trim(func.coalesce(column, ""))) == _farm(farm).lower()


def refuse_duplicate_donor(db: Session, organization_id: int, tag: str, farm: Optional[str],
                           exclude_id: Optional[int] = None) -> None:
    query = db.query(Donor.donor_id).filter(Donor.organization_id == organization_id, Donor.tag_id == tag.strip(),
                                            same_farm(Donor.farm_location, farm))
    if exclude_id is not None:
        query = query.filter(Donor.donor_id != exclude_id)
    if query.first() is not None:
        where = f" at {_farm(farm)}" if _farm(farm) else " with no farm recorded"
        raise HTTPException(status_code=409, detail=f"Donor with tag '{tag.strip()}'{where} already exists")


def remember_previous_tag(db: Session, record_type: str, record, new_tag: Optional[str], user: User) -> None:
    """FR2.7: keep the tag being replaced, if it is being replaced."""
    old = (record.tag_id or "").strip()
    if new_tag is None or not old or new_tag.strip() == old:
        return
    db.add(PreviousTag(organization_id=record.organization_id, record_type=record_type,
                       record_id=getattr(record, f"{record_type}_id"), tag=old, new_tag=new_tag.strip(),
                       replaced_by_user_id=user.user_id))  # FR2.29: the old tag and the new, with when
