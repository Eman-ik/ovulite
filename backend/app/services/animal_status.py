"""SRS FR2.27 (the Must gaps, step 21): an animal is Active, Sold or moved, Died or Culled, with a date and a reason.

An animal that is not Active cannot be scheduled from its status date on: no OPU session for a donor, no transfer,
synchronization (protocol enrolment), insemination or planned transfer for a recipient. What was recorded before that
date stays as it is and can still be edited, and a past event can still be entered with its own earlier date. A
deactivated animal (`active` false: a record entered in error) cannot be scheduled either.

A sire's status is recorded but blocks nothing: frozen semen is used long after a bull is sold or dies, so an IVF batch
or an insemination naming a sire that died is not refused (DEC-120, proposed).

A status other than Active needs its date and reason, and is refused when the animal already has an event on or after
that date (a transfer, an insemination or an OPU session): those records say she was there, so the date is wrong.
Every change is kept in `animal_status_changes`, also the change back to Active (with its reason) when a status was
recorded in error.
"""
from datetime import date
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.animal_status_change import AnimalStatusChange
from app.models.donor import Donor
from app.models.et_transfer import ETTransfer
from app.models.insemination import InseminationCycle
from app.models.opu_session import OPUSession
from app.models.opu_session_donor import OPUSessionDonor
from app.models.recipient import Recipient
from app.models.sire import Sire
from app.models.user import User


def kind_of(animal) -> str:
    return "donor" if isinstance(animal, Donor) else "recipient" if isinstance(animal, Recipient) else "sire"


def _key(animal) -> int:
    return animal.donor_id if isinstance(animal, Donor) else (
        animal.recipient_id if isinstance(animal, Recipient) else animal.sire_id)


def label(animal) -> str:
    if isinstance(animal, Sire):
        return f"Sire {animal.name}"
    return f"{'Donor' if isinstance(animal, Donor) else 'Recipient'} {animal.tag_id}"


def unavailable(animal, on_date: Optional[date]) -> Optional[str]:
    """Why nothing can be scheduled for this animal on `on_date`, or None when it can."""
    if animal is None:
        return None
    if not animal.active:
        return (f"{label(animal)} is deactivated: it stays in the records that name it, but nothing new can be "
                "scheduled for it (SRS FR2.27).")
    if animal.status == "Active":
        return None
    if on_date is not None and animal.status_date is not None and on_date < animal.status_date:
        return None  # a past event, entered after the status: it happened while she was still here
    when = animal.status_date.isoformat() if animal.status_date else "a date not recorded"
    return (f"{label(animal)} is recorded as {animal.status.lower()} on {when} ({animal.status_reason}): nothing can "
            "be scheduled for it from that date. Its history stays; an earlier event can still be entered with its "
            "own date, and a status recorded in error is set back to Active (SRS FR2.27).")


def refuse_if_unavailable(animal, on_date: Optional[date]) -> None:
    reason = unavailable(animal, on_date)
    if reason:
        raise HTTPException(status.HTTP_409_CONFLICT, reason)


def _event_from(db: Session, animal, on_date: date) -> Optional[str]:
    """The first recorded event of this animal on or after `on_date`, worded, or None."""
    if isinstance(animal, Recipient):
        transfer = (db.query(ETTransfer).filter(ETTransfer.recipient_id == animal.recipient_id,
                                                ETTransfer.et_date >= on_date)
                    .order_by(ETTransfer.et_date).first())
        if transfer is not None:
            name = f"ET {transfer.et_number}" if transfer.et_number is not None else f"transfer #{transfer.transfer_id}"
            return f"{name} on {transfer.et_date.isoformat()}"
        cycle = (db.query(InseminationCycle).filter(InseminationCycle.recipient_id == animal.recipient_id,
                                                     InseminationCycle.insemination_date >= on_date)
                 .order_by(InseminationCycle.insemination_date).first())
        if cycle is not None:
            return f"an insemination on {cycle.insemination_date.isoformat()}"
    if isinstance(animal, Donor):
        session = (db.query(OPUSession)
                   .filter(OPUSession.donor_links.any(OPUSessionDonor.donor_id == animal.donor_id),
                           OPUSession.opu_date >= on_date)
                   .order_by(OPUSession.opu_date).first())
        if session is not None:
            return f"OPU session #{session.opu_id} on {session.opu_date.isoformat()}"
    return None


def change(db: Session, animal, new_status: str, status_date: Optional[date], reason: str, user: User) -> None:
    """Set the animal's status and keep the change. The request model has checked the status and the date's range."""
    reason = (reason or "").strip()
    if not reason:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Give the reason for the status (SRS FR2.27).")
    if new_status != "Active":
        if status_date is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"Give the date the animal was {new_status.lower()} (SRS FR2.27).")
        later = _event_from(db, animal, status_date)
        if later:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"{label(animal)} has {later}, on or after {status_date.isoformat()}: she was still "
                                f"here then, so she cannot be {new_status.lower()} from that date. Check the date "
                                "(SRS FR2.27).")
    animal.status = new_status
    animal.status_date = status_date
    animal.status_reason = reason
    db.add(AnimalStatusChange(organization_id=animal.organization_id, animal_kind=kind_of(animal),
                              animal_id=_key(animal), status=new_status, status_date=status_date, reason=reason,
                              changed_by_user_id=user.user_id))
    # SRS FR2.28 (Phase 7c): the same animal in her other role takes the status too, by the same checks.
    from app.services.animal_identity import same_animal

    other = same_animal(db, animal)
    if other is not None and (other.status, other.status_date) != (new_status, status_date):
        later = _event_from(db, other, status_date) if new_status != "Active" else None
        if later:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"The same animal, as {label(other)}, has {later}, on or after "
                                f"{status_date.isoformat()}: check the date (SRS FR2.27, FR2.28).")
        other.status, other.status_date, other.status_reason = new_status, status_date, reason
        db.add(AnimalStatusChange(organization_id=other.organization_id, animal_kind=kind_of(other),
                                  animal_id=_key(other), status=new_status, status_date=status_date,
                                  reason=reason, changed_by_user_id=user.user_id))


def history(db: Session, animal) -> list[dict]:
    """Every status change of this animal, newest first, with who made it."""
    rows = (db.query(AnimalStatusChange, User.username)
            .outerjoin(User, User.user_id == AnimalStatusChange.changed_by_user_id)
            .filter(AnimalStatusChange.organization_id == animal.organization_id,
                    AnimalStatusChange.animal_kind == kind_of(animal), AnimalStatusChange.animal_id == _key(animal))
            .order_by(AnimalStatusChange.change_id.desc()).all())
    return [{"change_id": c.change_id, "status": c.status, "status_date": c.status_date, "reason": c.reason,
             "changed_by": username, "changed_at": c.changed_at} for c, username in rows]
