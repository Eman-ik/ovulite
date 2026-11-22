"""The frozen embryo bank's rules (migration 029, DEC-101; SRS FR3.16 to FR3.20, FR3.23, BR3.20, §3.12.3, DR-5).

* A frozen embryo has one place: a placement or move sets it, and the straw must be free (FR3.16, FR3.19).
* Its thaw is recorded once (FR3.20). A thaw takes it out of the bank: Thawed if it survived, otherwise Discarded with
  the reason "failed thaw". A thawed embryo is never frozen again, and Thawed is set only by a thaw (§3.12.3).
* A frozen embryo is transferred only after its thaw is recorded, and a Discarded embryo is never transferred (BR3.20).
* A client-owned embryo's storage ends, by default, a set number of years after its freezing (FR3.18): 2, as the
  owner answered in the vet session, or ``OVULITE_EMBRYO_STORAGE_YEARS``.
* What was never recorded is said so, never invented (FR3.23).
"""
import os
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import HTTPException

STORAGE_YEARS = int(os.environ.get("OVULITE_EMBRYO_STORAGE_YEARS", "2"))
OUT_OF_BANK = ("Thawed", "Transferred", "Discarded")
FAILED_THAW = "failed thaw"


def is_frozen(embryo) -> bool:
    return embryo.fresh_or_frozen == "Frozen" or embryo.status == "Frozen"


def thaw_of(db, embryo):
    from app.models.embryo_bank import EmbryoThaw

    return db.query(EmbryoThaw).filter(EmbryoThaw.embryo_id == embryo.embryo_id,
                                       EmbryoThaw.organization_id == embryo.organization_id).first()


FINAL = ("Transferred", "Discarded")


def check_status_change(embryo, new_status: Optional[str]) -> None:
    """Refuse (409) a status change the bank's lifecycle does not allow (§3.12.3)."""
    old = embryo.status
    if new_status == old:
        return
    if old in FINAL:
        # SRS FR3.7 (Phase 4d): Transferred and Discarded are final. A transfer that is voided or moved frees its
        # embryo itself; nothing else changes them.
        raise HTTPException(409, f"The embryo is {old}, which is final (FR3.7).")
    if new_status == "Thawed":
        raise HTTPException(409, "An embryo becomes Thawed only by its thaw record, which says when, who and whether "
                                 "it survived (FR3.20).")
    if old == "Thawed" and new_status == "Frozen":
        raise HTTPException(409, "A thawed embryo is never frozen again.")
    if old == "Frozen" and new_status in ("In Culture", "Transferable", "Transferred"):
        raise HTTPException(409, "A frozen embryo leaves the bank by its thaw: record the thaw (FR3.20).")


def leave_bank_if_out(embryo) -> None:
    """An embryo that is Thawed, Transferred or Discarded holds no straw."""
    if embryo.status in OUT_OF_BANK:
        embryo.storage_location_id = None


def _today() -> date:
    """The server's own date, as every other date rule uses (app/services/record_dates.py). It was the UTC date, which
    from midnight to 5 a.m. in Pakistan is yesterday, so a move dated today was refused as in the future."""
    return date.today()


def move(db, embryo, to_location_id: int, moved_on: date, technician_id, notes, user):
    """Place a frozen embryo in the bank, or move it (FR3.16, FR3.19). Returns the move recorded."""
    from app.models.embryo import Embryo
    from app.models.embryo_bank import EmbryoMove, StorageLocation

    if embryo.status in OUT_OF_BANK or thaw_of(db, embryo) is not None:
        raise HTTPException(409, f"Only an embryo in the bank is placed or moved; embryo {embryo.embryo_id} is "
                                 f"{embryo.status or 'not frozen'}.")
    place = db.query(StorageLocation).filter(StorageLocation.location_id == to_location_id,
                                             StorageLocation.organization_id == embryo.organization_id,
                                             StorageLocation.active.is_(True)).first()
    if place is None:
        raise HTTPException(422, "to_location_id does not identify an active storage location in your organization")
    if embryo.storage_location_id == place.location_id:
        raise HTTPException(409, f"Embryo {embryo.embryo_id} is already at {place.label}.")
    occupant = db.query(Embryo.embryo_id).filter(Embryo.storage_location_id == place.location_id,
                                                 Embryo.embryo_id != embryo.embryo_id).first()
    if occupant is not None:
        raise HTTPException(409, f"{place.label} already holds embryo {occupant.embryo_id}; one embryo per straw.")
    if moved_on > _today():
        raise HTTPException(422, "A move cannot be dated in the future.")
    if embryo.freezing_date and moved_on < embryo.freezing_date:
        raise HTTPException(422, "A move cannot come before the embryo's freezing (DR-5).")
    record = EmbryoMove(organization_id=embryo.organization_id, embryo_id=embryo.embryo_id,
                        from_location_id=embryo.storage_location_id, to_location_id=place.location_id,
                        moved_on=moved_on, technician_id=technician_id, recorded_by_user_id=user.user_id, notes=notes)
    db.add(record)
    embryo.storage_location_id = place.location_id
    embryo.fresh_or_frozen = "Frozen"
    if embryo.status != "Assigned":  # a reserved embryo stays reserved while it waits in the bank
        embryo.status = "Frozen"
    return record


def thaw(db, embryo, thawed_at: datetime, survived: bool, technician_id, stage, grade, notes, user):
    """Record the embryo's thaw (FR3.20). Returns the thaw recorded."""
    from app.models.embryo_bank import EmbryoThaw

    earlier = thaw_of(db, embryo)
    if earlier is not None:
        raise HTTPException(409, f"Embryo {embryo.embryo_id} was thawed on {earlier.thawed_at:%Y-%m-%d}; an embryo is "
                                 "thawed once.")
    if not is_frozen(embryo) or embryo.status in ("Transferred", "Discarded"):
        raise HTTPException(409, f"Only a frozen embryo is thawed; embryo {embryo.embryo_id} is "
                                 f"{embryo.status or embryo.fresh_or_frozen or 'not recorded as frozen'}.")
    when = thawed_at if thawed_at.tzinfo else thawed_at.replace(tzinfo=timezone.utc)
    if when > datetime.now(timezone.utc):
        raise HTTPException(422, "A thaw cannot be dated in the future.")
    if embryo.freezing_date and when.date() < embryo.freezing_date:
        raise HTTPException(422, f"The thaw ({when.date()}) is dated before the embryo's freezing ({embryo.freezing_date}); "
                                 "a thaw follows the freezing (DR-5, FR4.13).")
    record = EmbryoThaw(organization_id=embryo.organization_id, embryo_id=embryo.embryo_id, thawed_at=when,
                        technician_id=technician_id, survived=survived, stage=stage, grade=grade,
                        from_location_id=embryo.storage_location_id, recorded_by_user_id=user.user_id, notes=notes)
    db.add(record)
    embryo.storage_location_id = None
    if survived:
        embryo.status = "Thawed"
    else:
        embryo.status = "Discarded"
        embryo.discarded_reason = FAILED_THAW
    return record


def check_transferable(db, embryo) -> None:
    """BR3.20: a frozen embryo is transferred only after its thaw is recorded; a Discarded one never is."""
    if embryo is None:
        return
    if embryo.status == "In Culture":
        # SRS FR4.2 (Phase 4d): an embryo is offered once the laboratory records it Transferable.
        raise HTTPException(409, f"Embryo {embryo.embryo_id} is still in culture: it is transferred once the "
                                 "laboratory records it Transferable (BR4.2).")
    if embryo.status == "Discarded":
        reason = f" ({embryo.discarded_reason})" if embryo.discarded_reason else ""
        raise HTTPException(409, f"Embryo {embryo.embryo_id} is Discarded{reason} and cannot be transferred.")
    if is_frozen(embryo) and thaw_of(db, embryo) is None:
        raise HTTPException(409, f"Embryo {embryo.embryo_id} is frozen and has no thaw recorded. Record its thaw "
                                 "first (FR3.20).")


def link_thaw(db, embryo_id, transfer) -> None:
    """The thaw names the transfer it was for (FR3.20)."""
    from app.models.embryo_bank import EmbryoThaw

    if embryo_id is None:
        return
    record = db.query(EmbryoThaw).filter(EmbryoThaw.embryo_id == embryo_id,
                                         EmbryoThaw.organization_id == transfer.organization_id).first()
    if record is not None and record.transfer_id is None:
        record.transfer_id = transfer.transfer_id


def released_status(db, embryo) -> str:
    """The status an embryo returns to when the transfer that used it is undone: thawed, frozen or fresh as it was."""
    record = thaw_of(db, embryo)
    if record is not None:
        record.transfer_id = None
        return "Thawed"
    return "Frozen" if embryo.fresh_or_frozen == "Frozen" else "Transferable"


def check_owner(db, embryo) -> None:
    """FR3.18: a client-owned embryo's order line belongs to that client; its storage end date defaults from freezing."""
    from app.models.client_order import ClientOrder, ClientOrderLine

    if embryo.order_line_id is not None:
        client = (db.query(ClientOrder.client_id).join(ClientOrderLine, ClientOrderLine.order_id == ClientOrder.order_id)
                  .filter(ClientOrderLine.line_id == embryo.order_line_id,
                          ClientOrderLine.organization_id == embryo.organization_id).scalar())
        if client is None:
            raise HTTPException(422, "order_line_id does not identify an order line in your organization")
        if embryo.owner_client_id is None:
            embryo.owner_client_id = client
        elif embryo.owner_client_id != client:
            raise HTTPException(422, "The order line belongs to another client than the embryo's owner.")
    if embryo.owner_client_id is not None and embryo.storage_end_date is None and embryo.freezing_date is not None:
        # SRS FR3.18 (Phase 4c): the order's own storage years where it has them, else the default.
        embryo.storage_end_date = add_years(embryo.freezing_date, order_storage_years(db, embryo) or STORAGE_YEARS)


def check_freezing_date(db, embryo) -> None:
    """DR-5: freezing follows IVF and is not in the future."""
    from app.models.ivf_batch import IVFBatch

    if embryo.freezing_date is None:
        return
    if embryo.freezing_date > _today():
        raise HTTPException(422, "The freezing date cannot be in the future.")
    ivf = db.get(IVFBatch, embryo.ivf_batch_id) if embryo.ivf_batch_id else None
    if ivf is not None and ivf.ivf_date is not None and embryo.freezing_date < ivf.ivf_date:
        raise HTTPException(422, "Freezing follows IVF: the freezing date is before the IVF batch's date (DR-5).")


def order_storage_years(db, embryo) -> int | None:
    """The storage years of the order the embryo's order line belongs to, if that order sets them (FR3.18)."""
    if embryo.order_line_id is None:
        return None
    from app.models.client_order import ClientOrder, ClientOrderLine
    with db.no_autoflush:
        return (db.query(ClientOrder.storage_years).join(ClientOrderLine, ClientOrderLine.order_id == ClientOrder.order_id)
                .filter(ClientOrderLine.line_id == embryo.order_line_id,
                        ClientOrder.organization_id == embryo.organization_id).scalar())


def add_years(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:  # 29 February in a year without one
        return day.replace(year=day.year + years, day=28)


def bank_record(db, embryo) -> dict:
    """An embryo's bank record: place, freezing, owner, moves and thaw, saying what was never recorded (FR3.23)."""
    from app.models.client import Client
    from app.models.embryo_bank import EmbryoMove
    from app.models.user import User

    frozen = is_frozen(embryo)
    record = thaw_of(db, embryo)
    if embryo.storage_location is not None:
        location = embryo.storage_location.label
    elif frozen and embryo.status not in OUT_OF_BANK and record is None:
        location = "location not recorded"
    elif frozen:
        location = f"out of the bank ({embryo.status})"
    else:
        location = "not frozen"
    freezing = (embryo.freezing_date.isoformat() if embryo.freezing_date
                else "freezing date not recorded" if frozen else "not frozen")
    owner = "the programme"
    if embryo.owner_client_id is not None:
        owner = db.query(Client.name).filter(Client.client_id == embryo.owner_client_id).scalar() or "a client"
    moves = (db.query(EmbryoMove).filter(EmbryoMove.embryo_id == embryo.embryo_id,
                                         EmbryoMove.organization_id == embryo.organization_id)
             .order_by(EmbryoMove.moved_on, EmbryoMove.move_id).all())
    users = {m.recorded_by_user_id for m in moves} | ({record.recorded_by_user_id} if record else set())
    names = dict(db.query(User.user_id, User.username).filter(User.user_id.in_(users - {None})).all()) if users else {}
    return {
        "embryo_id": embryo.embryo_id, "status": embryo.status, "fresh_or_frozen": embryo.fresh_or_frozen,
        "location": location, "freezing": freezing, "freezing_date": embryo.freezing_date,
        "freezing_method": embryo.freezing_method, "frozen_by_technician_id": embryo.frozen_by_technician_id,
        "straw_label": embryo.straw_label, "owner": owner, "owner_client_id": embryo.owner_client_id,
        "order_line_id": embryo.order_line_id, "storage_end_date": embryo.storage_end_date,
        "moves": [move_response(m, names) for m in moves],
        "thaw": thaw_response(record, embryo, names) if record else None,
    }


def move_response(m, names: dict) -> dict:
    return {"move_id": m.move_id, "embryo_id": m.embryo_id, "from_location_id": m.from_location_id,
            "from_location": m.from_location.label if m.from_location else None, "to_location_id": m.to_location_id,
            "to_location": m.to_location.label, "moved_on": m.moved_on, "technician_id": m.technician_id,
            "recorded_by": names.get(m.recorded_by_user_id), "notes": m.notes}


def thaw_response(t, embryo, names: dict) -> dict:
    return {"thaw_id": t.thaw_id, "embryo_id": t.embryo_id, "thawed_at": t.thawed_at, "survived": t.survived,
            "technician_id": t.technician_id, "stage": t.stage, "grade": t.grade,
            "from_location": t.from_location.label if t.from_location else None, "transfer_id": t.transfer_id,
            "recorded_by": names.get(t.recorded_by_user_id), "notes": t.notes, "embryo_status": embryo.status}
