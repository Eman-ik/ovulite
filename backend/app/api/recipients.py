"""CRUD API endpoints for Recipients."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import ET_WRITE_ROLES, LAB_WRITE_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.recipient import Recipient
from app.models.user import User
from app.services.animal_tags import remember_previous_tag, same_farm
from app.services import animal_identity
from app.schemas.common import PaginatedResponse
from app.schemas.recipient import RecipientCreate, RecipientResponse, RecipientUpdate
from app.schemas.animal_status import AnimalStatusChangeRequest, AnimalStatusChangeResponse
from app.services import animal_status
from app.services.canonical_intake import near_duplicate_tag
from app.services.update_rules import checked_changes
from app.services.versions import EXPECTED_VERSION, check_version

router = APIRouter()


@router.get("/", response_model=PaginatedResponse[RecipientResponse])
def list_recipients(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(25, ge=1, le=100),
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Recipient).filter(Recipient.organization_id == current_user.organization_id)
    if search:
        q = q.filter(  # FR2.29: a tag it carried before finds it too
            Recipient.tag_id.ilike(f"%{search}%") | Recipient.farm_location.ilike(f"%{search}%")
            | Recipient.recipient_id.in_(animal_identity.tag_search(db, current_user.organization_id, "recipient",
                                                                    search))
        )
    total = q.count()
    items = q.order_by(Recipient.recipient_id).offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=items, total=total, page=page, page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{recipient_id}", response_model=RecipientResponse)
def get_recipient(recipient_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    r = db.query(Recipient).filter(
        Recipient.recipient_id == recipient_id, Recipient.organization_id == current_user.organization_id
    ).first()
    if not r:
        raise HTTPException(status_code=404, detail="Recipient not found")
    return r


@router.post("/", response_model=RecipientResponse, status_code=status.HTTP_201_CREATED)
def create_recipient(
    payload: RecipientCreate, confirm_near_duplicate: bool = False, db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    # tag_id is only unique per farm, not org-wide — the same tag can be a
    # different animal at a different farm (see the Recipient model's
    # UniqueConstraint for why).
    existing = db.query(Recipient).filter(
        Recipient.tag_id == payload.tag_id,
        Recipient.organization_id == current_user.organization_id,
        same_farm(Recipient.farm_location, payload.farm_location),  # REL-4: the farm in any letter case
    ).first()
    if existing:
        farm_note = f" at farm '{payload.farm_location}'" if payload.farm_location else " with no farm set"
        raise HTTPException(
            status_code=409, detail=f"Recipient with tag '{payload.tag_id}'{farm_note} already exists"
        )
    near_duplicate_tag(db, Recipient, current_user.organization_id, payload.tag_id, confirm_near_duplicate)  # FR2.30
    r = Recipient(**payload.model_dump(), organization_id=current_user.organization_id)
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


@router.put("/{recipient_id}", response_model=RecipientResponse)
def update_recipient(
    recipient_id: int, payload: RecipientUpdate, version: int | None = EXPECTED_VERSION, db: Session = Depends(get_db), current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    r = db.query(Recipient).filter(
        Recipient.recipient_id == recipient_id, Recipient.organization_id == current_user.organization_id
    ).first()
    if not r:
        raise HTTPException(status_code=404, detail="Recipient not found")
    check_version(db, r, version)
    changes = checked_changes(r, payload, RecipientCreate)
    if "tag_id" in changes or "farm_location" in changes:  # one recipient per tag and farm
        tag, farm = changes.get("tag_id", r.tag_id), changes.get("farm_location", r.farm_location)
        clash = db.query(Recipient.recipient_id).filter(
            Recipient.organization_id == r.organization_id, Recipient.recipient_id != r.recipient_id,
            Recipient.tag_id == tag, same_farm(Recipient.farm_location, farm)).first()
        if clash is not None:
            raise HTTPException(status_code=409, detail=f"Recipient with tag '{tag}' already exists at that farm")
    remember_previous_tag(db, "recipient", r, changes.get("tag_id"), current_user)  # FR2.7
    animal_identity.follow_tag(db, r, changes.get("tag_id"), current_user)  # FR2.28: the animal's new tag
    for key, value in changes.items():
        setattr(r, key, value)
    db.commit()
    db.refresh(r)
    return r


@router.delete("/{recipient_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipient(recipient_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_role(*ET_WRITE_ROLES))):
    r = db.query(Recipient).filter(
        Recipient.recipient_id == recipient_id, Recipient.organization_id == current_user.organization_id
    ).first()
    if not r:
        raise HTTPException(status_code=404, detail="Recipient not found")
    # Deactivated, never deleted: history refers to it (SRS FR2.13, DR-12; migration 026).
    r.active = False
    db.commit()


# ── Status: Active, Sold or moved, Died, Culled (SRS FR2.27, migration 038) ─────────────────────────────────────────

def _owned_recipient(db: Session, recipient_id: int, organization_id: int) -> Recipient:
    found = db.query(Recipient).filter(Recipient.recipient_id == recipient_id, Recipient.organization_id == organization_id).first()
    if found is None:
        raise HTTPException(status_code=404, detail="Recipient not found")
    return found


@router.post("/{recipient_id}/status", response_model=RecipientResponse)
def change_recipient_status(
    recipient_id: int, payload: AnimalStatusChangeRequest, version: int | None = EXPECTED_VERSION,
    db: Session = Depends(get_db), current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    """Record that the recipient was sold or moved, died or was culled (with the date and reason), or is Active again. A recipient that is not Active gets no transfer, protocol, insemination or plan from its status date on."""
    animal = _owned_recipient(db, recipient_id, current_user.organization_id)
    check_version(db, animal, version)
    animal_status.change(db, animal, payload.status, payload.status_date, payload.reason, current_user)
    db.commit()
    db.refresh(animal)
    return animal


@router.post("/{recipient_id}/as-donor")
def recipient_as_donor(recipient_id: int, db: Session = Depends(get_db),
                       current_user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    """SRS FR2.28: record this recipient as a donor too, one animal in two roles: the donor with her tag on her
    farm, or a new donor record. From then on a tag or status recorded on either is recorded on both."""
    animal = _owned_recipient(db, recipient_id, current_user.organization_id)
    donor, created = animal_identity.as_donor(db, animal, current_user)
    db.commit()
    return {"recipient_id": animal.recipient_id, "donor_id": donor.donor_id, "created": created}


@router.get("/{recipient_id}/history")
def recipient_history(recipient_id: int, db: Session = Depends(get_db),
                      current_user: User = Depends(get_current_user)):
    """SRS FR2.28, FR2.29: the animal's events from both her roles, and her re-tags, by date."""
    return animal_identity.history(db, _owned_recipient(db, recipient_id, current_user.organization_id))


@router.get("/{recipient_id}/status-history", response_model=list[AnimalStatusChangeResponse])
def recipient_status_history(recipient_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Every status change of the recipient, newest first, with who recorded it."""
    return animal_status.history(db, _owned_recipient(db, recipient_id, current_user.organization_id))
