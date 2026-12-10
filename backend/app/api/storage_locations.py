"""The bank's straw positions, a controlled list (SRS FR3.16, FR2.12; migration 029, DEC-101).

Read by the laboratory roles; added, renamed and deactivated by the laboratory's writers. A position that holds an
embryo is not deactivated: the embryo is moved first.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import LAB_WRITE_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.embryo import Embryo
from app.models.embryo_bank import StorageLocation
from app.models.user import User
from app.schemas.embryo_bank import (StorageLocationCreate, StorageLocationResponse, StorageLocationUpdate,
                                     StoragePlacesAdd)
from app.services.update_rules import checked_changes
from app.services.versions import EXPECTED_VERSION, check_version

router = APIRouter()
TAKEN = "That tank, canister, cane and position is already on the list."


def _occupants(db: Session, org: int) -> dict[int, int]:
    return dict(db.query(Embryo.storage_location_id, Embryo.embryo_id)
                .filter(Embryo.organization_id == org, Embryo.storage_location_id.isnot(None)).all())


def _response(place: StorageLocation, occupants: dict[int, int]) -> StorageLocationResponse:
    return StorageLocationResponse.model_validate(place, from_attributes=True).model_copy(
        update={"embryo_id": occupants.get(place.location_id)})


def _refuse_taken(db: Session, org: int, names: dict, location_id: Optional[int] = None) -> None:
    """The same straw position is listed once; asked first, so the database's own refusal stays the last word."""
    query = db.query(StorageLocation.location_id).filter(
        StorageLocation.organization_id == org,
        *(getattr(StorageLocation, key) == names[key] for key in ("tank", "canister", "cane", "position")))
    if location_id is not None:
        query = query.filter(StorageLocation.location_id != location_id)
    if query.first() is not None:
        raise HTTPException(409, TAKEN)


def _owned(db: Session, location_id: int, user: User) -> StorageLocation:
    place = db.query(StorageLocation).filter(StorageLocation.location_id == location_id,
                                             StorageLocation.organization_id == user.organization_id).first()
    if place is None:
        raise HTTPException(404, "Storage location not found")
    return place


@router.get("/", response_model=list[StorageLocationResponse])
def list_storage_locations(include_inactive: bool = Query(False), free_only: bool = Query(False),
                           db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """The bank's straw positions, by tank, canister, cane and position, with the embryo each holds."""
    query = db.query(StorageLocation).filter(StorageLocation.organization_id == current_user.organization_id)
    if not include_inactive:
        query = query.filter(StorageLocation.active.is_(True))
    occupants = _occupants(db, current_user.organization_id)
    places = query.order_by(StorageLocation.tank, StorageLocation.canister, StorageLocation.cane,
                            StorageLocation.position).all()
    return [_response(p, occupants) for p in places if not (free_only and p.location_id in occupants)]


def _cane_positions(db: Session, org: int, tank: str, canister: str, cane: str) -> list[int]:
    """The positions a cane already has, every one counted, an inactive one too (a number is never given twice)."""
    return sorted(int(p) for (p,) in db.query(StorageLocation.position).filter(
        StorageLocation.organization_id == org, StorageLocation.tank == tank, StorageLocation.canister == canister,
        StorageLocation.cane == cane) if str(p).isdigit())


def _next_position(db: Session, org: int, names: dict) -> int:
    have = _cane_positions(db, org, names["tank"], names["canister"], names["cane"])
    return (max(have) if have else 0) + 1


@router.post("/batch", response_model=list[StorageLocationResponse], status_code=status.HTTP_201_CREATED)
def add_storage_places(payload: StoragePlacesAdd, db: Session = Depends(get_db),
                       current_user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    """A cane's next straw positions, numbered on from its last (DEC-179): all of them, or none."""
    org = current_user.organization_id
    names = payload.model_dump(exclude={"count"})
    first = _next_position(db, org, names)
    if first + payload.count - 1 > 99:
        raise HTTPException(422, f"Cane {payload.cane} of canister {payload.canister} has positions up to {first - 1}; "
                                 f"{payload.count} more would pass 99, the most a label holds")
    places = [StorageLocation(**names, position=str(n), organization_id=org)
              for n in range(first, first + payload.count)]
    db.add_all(places)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, TAKEN)
    return [_response(p, {}) for p in places]


@router.post("/", response_model=StorageLocationResponse, status_code=status.HTTP_201_CREATED)
def create_storage_location(payload: StorageLocationCreate, db: Session = Depends(get_db),
                            current_user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    _refuse_taken(db, current_user.organization_id, payload.model_dump())
    nxt = _next_position(db, current_user.organization_id, payload.model_dump())
    if int(payload.position) > nxt:  # numbered from 1 with no gap (DEC-179)
        raise HTTPException(422, f"The next straw position on cane {payload.cane} of canister {payload.canister} is "
                                 f"{nxt}; positions are numbered from 1 without a gap")
    place = StorageLocation(**payload.model_dump(), organization_id=current_user.organization_id)
    db.add(place)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, TAKEN)
    db.refresh(place)
    return _response(place, {})


@router.put("/{location_id}", response_model=StorageLocationResponse)
def update_storage_location(location_id: int, payload: StorageLocationUpdate, version: Optional[int] = EXPECTED_VERSION,
                            db: Session = Depends(get_db),
                            current_user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    place = _owned(db, location_id, current_user)
    check_version(db, place, version)
    changes = checked_changes(place, payload, StorageLocationCreate)
    occupants = _occupants(db, current_user.organization_id)
    if changes.get("active") is False and location_id in occupants:
        raise HTTPException(409, f"{place.label} holds embryo {occupants[location_id]}; move it first.")
    _refuse_taken(db, current_user.organization_id,
                  {key: changes.get(key, getattr(place, key)) for key in ("tank", "canister", "cane", "position")},
                  location_id)
    for key, value in changes.items():
        setattr(place, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, TAKEN)
    db.refresh(place)
    return _response(place, occupants)


@router.delete("/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_storage_location(location_id: int, db: Session = Depends(get_db),
                                current_user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    """Deactivate, never delete: moves and thaws refer to the position (FR2.13)."""
    place = _owned(db, location_id, current_user)
    occupant = _occupants(db, current_user.organization_id).get(location_id)
    if occupant is not None:
        raise HTTPException(409, f"{place.label} holds embryo {occupant}; move it first.")
    place.active = False
    db.commit()
