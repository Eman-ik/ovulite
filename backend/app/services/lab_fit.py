"""What an OPU session or an IVF batch is asked about before it is saved (the end-to-end review's #11, DEC-206).

Each is almost always a slip on the form, never a rule of biology, so the person confirms it and the record is saved as
written (409 ``lab_mismatch`` until ``?confirm_mismatch=true``), like a fresh embryo past day 9 (DEC-202):

* a session for an order line that names a donor, without that donor among its donors;
* a donor whose breed is not the donor breed the order asks for (forms list the order's breed first, DEC-198);
* a donor that already has an OPU session on that day (the same OPU recorded twice);
* a batch for an order line that names a sire, with another sire, or a sire of another breed than the order asks for.

Nothing is asked about where a fact is not recorded.
"""
from __future__ import annotations

from typing import Iterable, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.client_order import ClientOrderLine
from app.models.donor import Donor
from app.models.opu_session import OPUSession
from app.models.opu_session_donor import OPUSessionDonor
from app.models.sire import Sire

LAB_MISMATCH = "lab_mismatch"


def _line(db: Session, organization_id: int, line_id: Optional[int]) -> Optional[ClientOrderLine]:
    if line_id is None:
        return None
    return db.query(ClientOrderLine).filter(ClientOrderLine.line_id == line_id,
                                            ClientOrderLine.organization_id == organization_id).first()


def _name(line: ClientOrderLine) -> str:
    return f"line {line.line_number or line.line_id} of {line.order.code or f'order {line.order_id}'}"


def _differs(a: Optional[str], b: Optional[str]) -> bool:
    return bool(a and b and a.strip().lower() != b.strip().lower())


def session_notes(db: Session, organization_id: int, line_id: Optional[int], donor_ids: Iterable[int], opu_date,
                  opu_id: Optional[int] = None, donor_lines: Optional[dict[int, int]] = None) -> list[str]:
    """What an OPU session as it will stand is asked about; `opu_id` is the session itself on an edit. `donor_lines`
    names the pooled donors collected for another order line than the session's (DEC-206)."""
    donor_ids = [d for d in donor_ids if d is not None]
    donors = {d.donor_id: d for d in db.query(Donor).filter(Donor.donor_id.in_(donor_ids),
                                                            Donor.organization_id == organization_id)} if donor_ids else {}
    out: list[str] = []
    served: dict[int, list[int]] = {}  # each line, with the donors collected for it
    for donor_id in donor_ids:
        mine = (donor_lines or {}).get(donor_id, line_id)
        if mine is not None:
            served.setdefault(mine, []).append(donor_id)
    for each, theirs in served.items():
        line = _line(db, organization_id, each)
        if line is None:
            continue
        if line.donor_id is not None and line.donor_id not in theirs:
            wanted = db.get(Donor, line.donor_id)
            out.append(f"{_name(line).capitalize()} is for donor {wanted.tag_id if wanted else line.donor_id}, who is not "
                       "among the donors collected for it.")
        for donor in (donors[d] for d in theirs if d in donors):
            if _differs(donor.breed, line.order.donor_breed):
                out.append(f"Donor {donor.tag_id} is {donor.breed}; {_name(line)} asks for a {line.order.donor_breed} "
                           "donor.")
    if opu_date is not None and donor_ids:
        twice = (db.query(OPUSession).join(OPUSessionDonor, OPUSessionDonor.opu_id == OPUSession.opu_id)
                 .filter(OPUSession.organization_id == organization_id, OPUSession.opu_date == opu_date,
                         OPUSessionDonor.donor_id.in_(donor_ids),
                         *([OPUSession.opu_id != opu_id] if opu_id else [])).first())
        if twice is not None:
            out.append(f"An OPU session on {opu_date.isoformat()} is already recorded for {twice.donor_label or 'this donor'}"
                       f" (session {twice.opu_id}): is this the same OPU?")
    return out


def batch_notes(db: Session, organization_id: int, line_id: Optional[int], sire_id: Optional[int]) -> list[str]:
    """What an IVF batch as it will stand is asked about."""
    line = _line(db, organization_id, line_id)
    sire = db.get(Sire, sire_id) if sire_id is not None else None
    if line is None or sire is None or sire.organization_id != organization_id:
        return []
    out = []
    if line.sire_id is not None and line.sire_id != sire.sire_id:
        wanted = db.get(Sire, line.sire_id)
        out.append(f"{_name(line).capitalize()} is for sire {wanted.name if wanted else line.sire_id}; this batch names "
                   f"{sire.name}.")
    if _differs(sire.breed, line.order.sire_breed):
        out.append(f"Sire {sire.name} is {sire.breed}; {_name(line)} asks for a {line.order.sire_breed} sire.")
    return out


def ask(notes: list[str], confirmed: bool) -> None:
    """Refuse until the person confirms what the notes say (409 ``lab_mismatch``)."""
    if notes and not confirmed:
        raise HTTPException(409, detail={"code": LAB_MISMATCH, "message": " ".join(notes)})
