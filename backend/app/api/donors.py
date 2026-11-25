"""CRUD API endpoints for Donors."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import ET_WRITE_ROLES, LAB_WRITE_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.donor import Donor
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.donor import DonorCreate, DonorResponse, DonorUpdate
from app.schemas.animal_status import AnimalStatusChangeRequest, AnimalStatusChangeResponse
from app.services import animal_status
from app.services.animal_tags import refuse_duplicate_donor, remember_previous_tag
from app.services import animal_identity
from app.services.canonical_intake import near_duplicate_tag
from app.services.update_rules import checked_changes
from app.services.versions import EXPECTED_VERSION, check_version

router = APIRouter()


@router.get("/", response_model=PaginatedResponse[DonorResponse])
def list_donors(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(25, ge=1, le=100),
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List donors with pagination and optional search."""
    q = db.query(Donor).filter(Donor.organization_id == current_user.organization_id)
    if search:
        q = q.filter(
            Donor.tag_id.ilike(f"%{search}%")
            | Donor.breed.ilike(f"%{search}%")
            | Donor.donor_id.in_(animal_identity.tag_search(db, current_user.organization_id, "donor", search))
        )
    total = q.count()
    items = q.order_by(Donor.donor_id).offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=items, total=total, page=page, page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{donor_id}", response_model=DonorResponse)
def get_donor(
    donor_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get a single donor by ID."""
    donor = db.query(Donor).filter(
        Donor.donor_id == donor_id, Donor.organization_id == current_user.organization_id
    ).first()
    if not donor:
        raise HTTPException(status_code=404, detail="Donor not found")
    return donor


@router.post("/", response_model=DonorResponse, status_code=status.HTTP_201_CREATED)
def create_donor(
    payload: DonorCreate,
    confirm_near_duplicate: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    """Create a new donor."""
    refuse_duplicate_donor(db, current_user.organization_id, payload.tag_id, payload.farm_location)  # FR2.1
    near_duplicate_tag(db, Donor, current_user.organization_id, payload.tag_id, confirm_near_duplicate)  # FR2.30
    donor = Donor(**payload.model_dump(), organization_id=current_user.organization_id)
    db.add(donor)
    db.commit()
    db.refresh(donor)
    return donor


@router.put("/{donor_id}", response_model=DonorResponse)
def update_donor(
    donor_id: int,
    payload: DonorUpdate,
    version: int | None = EXPECTED_VERSION,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    """Update a donor."""
    donor = db.query(Donor).filter(
        Donor.donor_id == donor_id, Donor.organization_id == current_user.organization_id
    ).first()
    if not donor:
        raise HTTPException(status_code=404, detail="Donor not found")
    check_version(db, donor, version)
    update_data = checked_changes(donor, payload, DonorCreate)
    if "tag_id" in update_data or "farm_location" in update_data:  # FR2.1: still one donor per tag and farm
        refuse_duplicate_donor(db, donor.organization_id, update_data.get("tag_id", donor.tag_id),
                               update_data.get("farm_location", donor.farm_location), exclude_id=donor.donor_id)
    remember_previous_tag(db, "donor", donor, update_data.get("tag_id"), current_user)  # FR2.7
    animal_identity.follow_tag(db, donor, update_data.get("tag_id"), current_user)  # FR2.28
    for key, value in update_data.items():
        setattr(donor, key, value)
    db.commit()
    db.refresh(donor)
    return donor


@router.delete("/{donor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_donor(
    donor_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    """Deactivate a donor (FR2.13): kept for the records that name it, out of new choices."""
    donor = db.query(Donor).filter(
        Donor.donor_id == donor_id, Donor.organization_id == current_user.organization_id
    ).first()
    if not donor:
        raise HTTPException(status_code=404, detail="Donor not found")
    # Deactivated, never deleted: history refers to it (SRS FR2.13, DR-12; migration 026).
    donor.active = False
    db.commit()


# ── Status: Active, Sold or moved, Died, Culled (SRS FR2.27, migration 038) ─────────────────────────────────────────

def _owned_donor(db: Session, donor_id: int, organization_id: int) -> Donor:
    found = db.query(Donor).filter(Donor.donor_id == donor_id, Donor.organization_id == organization_id).first()
    if found is None:
        raise HTTPException(status_code=404, detail="Donor not found")
    return found


@router.post("/{donor_id}/as-recipient")
def donor_as_recipient(donor_id: int, db: Session = Depends(get_db),
                       current_user: User = Depends(require_role(*ET_WRITE_ROLES))):
    """SRS FR2.28: record this donor as a recipient too, one animal in two roles."""
    donor = db.query(Donor).filter(Donor.donor_id == donor_id,
                                   Donor.organization_id == current_user.organization_id).first()
    if donor is None:
        raise HTTPException(status_code=404, detail="Donor not found")
    recipient, created = animal_identity.as_recipient(db, donor, current_user)
    db.commit()
    return {"donor_id": donor.donor_id, "recipient_id": recipient.recipient_id, "created": created}


@router.get("/{donor_id}/history")
def donor_history(donor_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """SRS FR2.28, FR2.29: the animal's events from both her roles, and her re-tags, by date."""
    donor = db.query(Donor).filter(Donor.donor_id == donor_id,
                                   Donor.organization_id == current_user.organization_id).first()
    if donor is None:
        raise HTTPException(status_code=404, detail="Donor not found")
    return animal_identity.history(db, donor)


@router.post("/{donor_id}/status", response_model=DonorResponse)
def change_donor_status(
    donor_id: int, payload: AnimalStatusChangeRequest, version: int | None = EXPECTED_VERSION,
    db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    """Record that the donor was sold or moved, died or was culled (with the date and reason), or is Active again. A donor that is not Active gets no new OPU session from its status date on."""
    animal = _owned_donor(db, donor_id, current_user.organization_id)
    check_version(db, animal, version)
    animal_status.change(db, animal, payload.status, payload.status_date, payload.reason, current_user)
    db.commit()
    db.refresh(animal)
    return animal


@router.get("/{donor_id}/status-history", response_model=list[AnimalStatusChangeResponse])
def donor_status_history(donor_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Every status change of the donor, newest first, with who recorded it."""
    return animal_status.history(db, _owned_donor(db, donor_id, current_user.organization_id))
