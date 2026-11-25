"""CRUD API endpoints for Sires."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.dependencies import LAB_WRITE_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.sire import Sire
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.sire import SireCreate, SireResponse, SireUpdate
from app.schemas.animal_status import AnimalStatusChangeRequest, AnimalStatusChangeResponse
from app.services import animal_status
from app.services.update_rules import checked_changes
from app.services.versions import EXPECTED_VERSION, check_version

from app.services import controlled_lists

router = APIRouter()


@router.get("/", response_model=PaginatedResponse[SireResponse])
def list_sires(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(25, ge=1, le=100),
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Sire).filter(Sire.organization_id == current_user.organization_id)
    if search:
        q = q.filter(Sire.name.ilike(f"%{search}%") | Sire.breed.ilike(f"%{search}%"))
    total = q.count()
    items = q.order_by(Sire.sire_id).offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=items, total=total, page=page, page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{sire_id}", response_model=SireResponse)
def get_sire(sire_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    sire = db.query(Sire).filter(
        Sire.sire_id == sire_id, Sire.organization_id == current_user.organization_id
    ).first()
    if not sire:
        raise HTTPException(status_code=404, detail="Sire not found")
    return sire


@router.post("/", response_model=SireResponse, status_code=status.HTTP_201_CREATED)
def create_sire(
    payload: SireCreate, db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    # SRS REL-4, FR2.12 (Phase 4b): the same bull written in other capitals or with spaces around is not a new sire.
    existing = db.query(Sire).filter(
        func.lower(func.trim(Sire.name)) == payload.name.strip().lower(),
        Sire.organization_id == current_user.organization_id,
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Sire named '{payload.name}' already exists")
    values = controlled_lists.check_values(db, current_user.organization_id, "sire", payload.model_dump())  # FR2.12
    sire = Sire(**values, organization_id=current_user.organization_id)
    db.add(sire)
    db.commit()
    db.refresh(sire)
    return sire


@router.put("/{sire_id}", response_model=SireResponse)
def update_sire(
    sire_id: int, payload: SireUpdate, version: int | None = EXPECTED_VERSION, db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    sire = db.query(Sire).filter(
        Sire.sire_id == sire_id, Sire.organization_id == current_user.organization_id
    ).first()
    if not sire:
        raise HTTPException(status_code=404, detail="Sire not found")
    check_version(db, sire, version)
    changes = controlled_lists.check_values(db, current_user.organization_id, "sire",
                                            checked_changes(sire, payload, SireCreate), sire)  # FR2.12
    for key, value in changes.items():
        setattr(sire, key, value)
    db.commit()
    db.refresh(sire)
    return sire


@router.delete("/{sire_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sire(sire_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    sire = db.query(Sire).filter(
        Sire.sire_id == sire_id, Sire.organization_id == current_user.organization_id
    ).first()
    if not sire:
        raise HTTPException(status_code=404, detail="Sire not found")
    # Deactivated, never deleted: history refers to it (SRS FR2.13, DR-12; migration 026).
    sire.active = False
    db.commit()


# ── Status: Active, Sold or moved, Died, Culled (SRS FR2.27, migration 038) ─────────────────────────────────────────

def _owned_sire(db: Session, sire_id: int, organization_id: int) -> Sire:
    found = db.query(Sire).filter(Sire.sire_id == sire_id, Sire.organization_id == organization_id).first()
    if found is None:
        raise HTTPException(status_code=404, detail="Sire not found")
    return found


@router.post("/{sire_id}/status", response_model=SireResponse)
def change_sire_status(
    sire_id: int, payload: AnimalStatusChangeRequest, version: int | None = EXPECTED_VERSION,
    db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    """Record that the sire was sold or moved, died or was culled (with the date and reason), or is Active again. A sire's status blocks nothing: its frozen semen stays usable (DEC-120)."""
    animal = _owned_sire(db, sire_id, current_user.organization_id)
    check_version(db, animal, version)
    animal_status.change(db, animal, payload.status, payload.status_date, payload.reason, current_user)
    db.commit()
    db.refresh(animal)
    return animal


@router.get("/{sire_id}/status-history", response_model=list[AnimalStatusChangeResponse])
def sire_status_history(sire_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Every status change of the sire, newest first, with who recorded it."""
    return animal_status.history(db, _owned_sire(db, sire_id, current_user.organization_id))
