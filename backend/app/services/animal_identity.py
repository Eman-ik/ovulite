"""One animal in two roles, and its tags over time (SRS FR2.28, FR2.29; Phase 7c, migration 050, DEC-140).

A cow first used as a recipient and later as a donor (or the other way round) keeps one identity: her recipient record
names her donor record (`recipients.donor_id`, one link per animal). From then on a new tag, or a status (sold, died,
culled), recorded on either record is recorded on both, and her history is one list from both roles. Nothing is
merged: each role keeps its own record and its own links to sessions, embryos and transfers.

A re-tag keeps the old tag and the new one with when it was recorded (`previous_tags`); a search finds the animal by
either, and duplicate checks look at the current tag only.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.donor import Donor
from app.models.et_transfer import ETTransfer
from app.models.insemination import InseminationCycle
from app.models.opu_session import OPUSession
from app.models.opu_session_donor import OPUSessionDonor
from app.models.previous_tag import PreviousTag
from app.models.recipient import Recipient
from app.models.user import User
from app.services.animal_tags import refuse_duplicate_donor, same_farm


def linked_recipient(db: Session, donor: Donor) -> Optional[Recipient]:
    return db.query(Recipient).filter(Recipient.organization_id == donor.organization_id,
                                      Recipient.donor_id == donor.donor_id).first()


def same_animal(db: Session, animal):
    """The record of the same animal in her other role, or None."""
    if isinstance(animal, Recipient):
        return db.get(Donor, animal.donor_id) if animal.donor_id else None
    if isinstance(animal, Donor):
        return linked_recipient(db, animal)
    return None


def _refuse_unless_active(animal, kind: str) -> None:
    if (animal.status or "Active") != "Active":
        raise HTTPException(409, f"The {kind} is {animal.status.lower()}: she cannot take another role (SRS FR2.28).")


def as_donor(db: Session, recipient: Recipient, user: User) -> tuple[Donor, bool]:
    """Record the recipient as a donor too: the donor with her tag on her farm, or a new one. (donor, created)."""
    if recipient.donor_id:
        raise HTTPException(409, f"Recipient {recipient.tag_id} is already recorded as donor #{recipient.donor_id}.")
    _refuse_unless_active(recipient, "recipient")
    donor = db.query(Donor).filter(Donor.organization_id == recipient.organization_id,
                                   Donor.tag_id == recipient.tag_id.strip(),
                                   same_farm(Donor.farm_location, recipient.farm_location)).first()
    created = donor is None
    if donor is not None and linked_recipient(db, donor) is not None:
        raise HTTPException(409, f"Donor {donor.tag_id} is already recorded as another recipient.")
    if donor is None:
        donor = Donor(organization_id=recipient.organization_id, tag_id=recipient.tag_id.strip(),
                      farm_location=recipient.farm_location, breed=recipient.breed, birth_date=recipient.birth_date,
                      parity=recipient.parity, notes=f"Recorded as a donor from recipient {recipient.tag_id} (FR2.28).")
        db.add(donor)
        db.flush()
    recipient.donor_id = donor.donor_id
    return donor, created


def as_recipient(db: Session, donor: Donor, user: User) -> tuple[Recipient, bool]:
    """Record the donor as a recipient too: the recipient with her tag on her farm, or a new one."""
    if linked_recipient(db, donor) is not None:
        raise HTTPException(409, f"Donor {donor.tag_id} is already recorded as a recipient.")
    _refuse_unless_active(donor, "donor")
    recipient = db.query(Recipient).filter(Recipient.organization_id == donor.organization_id,
                                           Recipient.tag_id == donor.tag_id.strip(),
                                           same_farm(Recipient.farm_location, donor.farm_location)).first()
    created = recipient is None
    if recipient is not None and recipient.donor_id:
        raise HTTPException(409, f"Recipient {recipient.tag_id} is already recorded as another donor.")
    if recipient is None:
        recipient = Recipient(organization_id=donor.organization_id, tag_id=donor.tag_id.strip(),
                              farm_location=donor.farm_location, breed=donor.breed, birth_date=donor.birth_date,
                              parity=donor.parity, notes=f"Recorded as a recipient from donor {donor.tag_id} (FR2.28).")
        db.add(recipient)
        db.flush()
    recipient.donor_id = donor.donor_id
    return recipient, created


def follow_tag(db: Session, animal, new_tag: Optional[str], user: User) -> None:
    """FR2.28: a new tag on one role's record is the animal's new tag, so the other record takes it too (kept as a
    re-tag there as well). Refused if the other role already has an animal with that tag on that farm."""
    from app.services.animal_tags import remember_previous_tag

    other = same_animal(db, animal)
    if other is None or new_tag is None or new_tag.strip() == (other.tag_id or "").strip():
        return
    tag = new_tag.strip()
    if isinstance(other, Donor):
        refuse_duplicate_donor(db, other.organization_id, tag, other.farm_location, exclude_id=other.donor_id)
        remember_previous_tag(db, "donor", other, tag, user)
    else:
        clash = db.query(Recipient.recipient_id).filter(
            Recipient.organization_id == other.organization_id, Recipient.recipient_id != other.recipient_id,
            Recipient.tag_id == tag, same_farm(Recipient.farm_location, other.farm_location)).first()
        if clash is not None:
            raise HTTPException(409, f"The same animal's recipient record cannot take tag '{tag}': another recipient "
                                     "has it at that farm (SRS FR2.28).")
        remember_previous_tag(db, "recipient", other, tag, user)
    other.tag_id = tag


def tag_search(db: Session, organization_id: int, record_type: str, text: str):
    """FR2.29: the ids of the animals of this kind that once carried a tag like `text`."""
    return (db.query(PreviousTag.record_id)
            .filter(PreviousTag.organization_id == organization_id, PreviousTag.record_type == record_type,
                    PreviousTag.tag.ilike(f"%{text}%")))


def _retags(db: Session, record_type: str, record_id: int, organization_id: int, role: str) -> list[dict]:
    rows = (db.query(PreviousTag, User.username).outerjoin(User, User.user_id == PreviousTag.replaced_by_user_id)
            .filter(PreviousTag.organization_id == organization_id, PreviousTag.record_type == record_type,
                    PreviousTag.record_id == record_id).all())
    return [{"date": p.replaced_at.date() if p.replaced_at else None, "role": role, "kind": "re-tag",
             "text": f"Re-tagged from {p.tag} to {p.new_tag}" if p.new_tag else f"Tag {p.tag} replaced",
             "by": username, "record": None} for p, username in rows]


def history(db: Session, animal) -> dict:
    """FR2.28: the animal's events from both her roles, by date (undated last), each naming its role and record."""
    from app.services import animal_status

    donor = animal if isinstance(animal, Donor) else same_animal(db, animal)
    recipient = animal if isinstance(animal, Recipient) else same_animal(db, animal)
    events: list[dict] = []
    if donor is not None:
        sessions = (db.query(OPUSession).filter(OPUSession.organization_id == donor.organization_id,
                                                OPUSession.donor_links.any(OPUSessionDonor.donor_id == donor.donor_id))
                    .all())
        for s in sessions:
            recovered = f"{s.oocytes_recovered} oocytes recovered" if s.oocytes_recovered is not None \
                else "oocytes not recorded"
            events.append({"date": s.opu_date, "role": "Donor", "kind": "OPU",
                           "text": f"OPU session: {recovered}" + (" (pooled with other donors)" if s.pooled else ""),
                           "by": None, "record": {"type": "opu", "id": s.opu_id}})
        events += [{"date": c["status_date"], "role": "Donor", "kind": "status",
                    "text": f"Status {c['status']}: {c['reason']}", "by": c["changed_by"], "record": None}
                   for c in animal_status.history(db, donor)]
        events += _retags(db, "donor", donor.donor_id, donor.organization_id, "Donor")
    if recipient is not None:
        for t in db.query(ETTransfer).filter(ETTransfer.organization_id == recipient.organization_id,
                                             ETTransfer.recipient_id == recipient.recipient_id).all():
            result = t.pc1_result or "no result yet"
            label = f"ET {t.et_number}" if t.et_number is not None else "a transfer"
            events.append({"date": t.et_date, "role": "Recipient", "kind": "transfer",
                           "text": f"Embryo transfer {label}: first check {result}", "by": None,
                           "record": {"type": "transfer", "id": t.transfer_id}})
        for c in db.query(InseminationCycle).filter(InseminationCycle.organization_id == recipient.organization_id,
                                                    InseminationCycle.recipient_id == recipient.recipient_id).all():
            events.append({"date": c.insemination_date or c.protocol_start_date, "role": "Recipient",
                           "kind": "insemination", "text": f"Insemination cycle: {c.decision}", "by": None,
                           "record": {"type": "insemination", "id": c.cycle_id}})
        events += [{"date": c["status_date"], "role": "Recipient", "kind": "status",
                    "text": f"Status {c['status']}: {c['reason']}", "by": c["changed_by"], "record": None}
                   for c in animal_status.history(db, recipient)]
        events += _retags(db, "recipient", recipient.recipient_id, recipient.organization_id, "Recipient")
    events.sort(key=lambda e: (e["date"] is None, e["date"] or ""), reverse=False)
    return {"donor_id": donor.donor_id if donor else None, "donor_tag": donor.tag_id if donor else None,
            "recipient_id": recipient.recipient_id if recipient else None,
            "recipient_tag": recipient.tag_id if recipient else None, "events": events}
