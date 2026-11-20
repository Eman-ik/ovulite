"""What an import would do, shown before it is committed (Phase 1 steps 25 and 26).

* FR2.36: a row whose ET number is already recorded is compared with that transfer, field by field, for the fields the
  file carries. Nothing is overwritten silently: the row is skipped unless the user gives a reason to update it, and the
  update goes through the corrections rule (FR2.46): each recorded key field changed is kept with its reason. Only the
  transfer's own values are updated by an import; a different recipient, donor or sire is shown and changed on the
  transfer's page.
* FR2.44: the records the import would create: new recipients, donors, sires, farms, technicians and protocols, with
  their names, so a misspelt name cannot create a phantom animal or technician unnoticed.
* FR2.30: the tags already recorded, for the near-duplicate check.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.middleware.error_handler import public_errors
from app.models.donor import Donor
from app.models.et_transfer import ETTransfer
from app.models.protocol import Protocol
from app.models.recipient import Recipient
from app.models.sire import Sire
from app.models.technician import Technician
from app.models.user import User
from app.schemas.et_transfer import ETTransferCreate
from app.services.corrections import note_corrections
from app.services.pregnancy_results import normalize_pregnancy_result

# The transfer's own values an import may update (with a reason); their names are the same on both sides.
UPDATABLE = ("et_date", "farm_location", "bc_score", "cl_measure_mm", "cl_side", "heat_observed", "estrus_date",
             "pc1_date", "pc1_result", "pc2_date", "pc2_result")
# Shown when they differ, changed on the transfer's page only.
LINKED = {
    "recipient_tag": lambda t: t.recipient.tag_id if t.recipient else None,
    "donor_tag": lambda t: t.embryo.donor.tag_id if t.embryo and t.embryo.donor else None,
    "sire_name": lambda t: t.embryo.sire.name if t.embryo and t.embryo.sire else None,
}


def _plain(field: str, value):
    """A value as both sides can be compared: dates as ISO text, numbers as numbers, results by their meaning."""
    if value is None:
        return None
    if field in ("pc1_result", "pc2_result"):
        return normalize_pregnancy_result(value) or str(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (Decimal, float, int)) and not isinstance(value, bool):
        return float(value)
    return str(value).strip() if isinstance(value, str) else value


def differences(transfer: ETTransfer, value, mapped: set[str]) -> list[dict]:
    out = []
    for field in UPDATABLE:
        if field in mapped:
            recorded, in_file = _plain(field, getattr(transfer, field)), _plain(field, getattr(value, field))
            if recorded != in_file:
                out.append({"field": field, "recorded": recorded, "in_file": in_file, "updatable": True})
    for field, read in LINKED.items():
        if field in mapped:
            recorded, in_file = read(transfer), getattr(value, field)
            if (recorded or None) != (in_file or None):
                out.append({"field": field, "recorded": recorded, "in_file": in_file, "updatable": False})
    return out


def matching_rows(db: Session, organization_id: int, matching: list, mapped: set[str]) -> list[dict]:
    """FR2.36: each row whose ET number is recorded, with its transfer and the differences."""
    out = []
    for row, value in matching:
        transfer = (db.query(ETTransfer).filter(ETTransfer.organization_id == organization_id,
                                                ETTransfer.et_number == value.et_number).first())
        if transfer is not None:
            out.append({"row": row, "et_number": value.et_number, "transfer_id": transfer.transfer_id,
                        "differences": differences(transfer, value, mapped)})
    return out


def existing_tags(db: Session, organization_id: int) -> dict[str, set[str]]:
    return {"recipient_tag": {t for t, in db.query(Recipient.tag_id).filter(Recipient.organization_id == organization_id)},
            "donor_tag": {t for t, in db.query(Donor.tag_id).filter(Donor.organization_id == organization_id)}}


def side_effects(db: Session, organization_id: int, accepted: list) -> dict:
    """FR2.44: the records committing these rows would create."""
    def new(values: set, known: set) -> dict:
        names = sorted(v for v in values if v and v not in known)
        return {"count": len(names), "names": names[:25]}

    org = organization_id
    recipients = {(v.recipient_tag, v.farm_location) for _, v in accepted}
    known_recipients = set(db.query(Recipient.tag_id, Recipient.farm_location).filter(Recipient.organization_id == org))
    farms_known = {f for f, in db.query(Recipient.farm_location).filter(Recipient.organization_id == org)} | \
                  {f for f, in db.query(ETTransfer.farm_location).filter(ETTransfer.organization_id == org)}
    names = lambda model, column: {n for n, in db.query(column).filter(model.organization_id == org)}  # noqa: E731
    new_recipients = sorted(f"{tag} ({farm})" for tag, farm in recipients if (tag, farm) not in known_recipients)
    return {
        "recipients": {"count": len(new_recipients), "names": new_recipients[:25]},
        "donors": new({v.donor_tag for _, v in accepted}, names(Donor, Donor.tag_id)),
        "sires": new({v.sire_name for _, v in accepted}, names(Sire, Sire.name)),
        "farms": new({v.farm_location for _, v in accepted}, farms_known),
        "technicians": new({v.technician_name for _, v in accepted}, names(Technician, Technician.name)),
        "protocols": new({v.protocol_name for _, v in accepted}, names(Protocol, Protocol.name)),
    }


def apply_update(db: Session, organization_id: int, row: int, value, mapped: set[str], reason: str, user: User) -> list[str]:
    """FR2.36, FR2.46: update a recorded transfer from its row, with the reason; returns the fields changed."""
    transfer = (db.query(ETTransfer).filter(ETTransfer.organization_id == organization_id,
                                            ETTransfer.et_number == value.et_number).first())
    if transfer is None:
        raise HTTPException(409, f"Row {row}: ET {value.et_number} is no longer recorded; preview the file again.")
    changes = {d["field"]: getattr(value, d["field"]) for d in differences(transfer, value, mapped) if d["updatable"]}
    if not changes:
        return []
    combined = {key: getattr(transfer, key) for key in ETTransferCreate.model_fields}
    combined.update(changes)
    try:
        ETTransferCreate.model_validate(combined)
    except ValidationError as error:
        raise HTTPException(422, detail={"row": row, "errors": public_errors(error.errors())})
    note_corrections(db, transfer, changes, reason, user)
    for field, new in changes.items():
        setattr(transfer, field, new)
    return sorted(changes)


def check_confirmed(report: dict, confirmed: bool) -> None:
    """FR2.30: possible duplicate tags are imported only once the user confirms them as written."""
    flagged = report.get("near_duplicates") or []
    if flagged and not confirmed:
        listed = "; ".join(f"row {f['row']}: {f['value']} ~ {', '.join(f['matches'])}" for f in flagged[:10])
        raise HTTPException(409, {"code": "near_duplicate_tags", "near_duplicates": flagged,
                                  "message": f"Possible duplicate tags ({listed}). Correct the file, or confirm that "
                                             "they are different animals (SRS FR2.30)."})


def reason_for(updates: dict, row: int) -> Optional[str]:
    reason = (updates.get(str(row)) or updates.get(row) or "").strip() if updates else ""
    return reason or None
