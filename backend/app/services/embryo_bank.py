"""The frozen embryo bank's rules (migration 029, DEC-101; SRS FR3.16 to FR3.20, FR3.23, BR3.20, §3.12.3, DR-5).

* A fresh embryo becomes Frozen only by its freezing (``freeze()``, DEC-180), which records the day, how, by whom and
  the storage end; a raw status change to Frozen is refused, and a straw is given only to a frozen embryo.
* A frozen embryo has one place: a placement or move sets it, and the straw must be free (FR3.16, FR3.19).
* Its thaw is recorded once (FR3.20). A thaw takes it out of the bank: Thawed if it survived, otherwise Discarded with
  the reason "failed thaw". A thawed embryo is never frozen again, and Thawed is set only by a thaw (§3.12.3).
* A frozen embryo is transferred only after its thaw is recorded, and a Discarded embryo is never transferred (BR3.20).
* A client-owned embryo's storage ends the months its order gives after its freezing (FR3.18, migration 061); an order
  of 0 months has its embryos not frozen at all. With no order, or an older order that gives none, a set number of
  years: 2, as the owner answered in the vet session, or ``OVULITE_EMBRYO_STORAGE_YEARS``.
* An embryo from an IVF batch that serves an order line serves it too, unless it names another (DEC-172).
* An embryo is frozen while it is fresh (owner, 13 December 2026; DEC-192): within ``FREEZE_WITHIN_DAYS`` of the day it
  was made (its IVF, else the day its record was made), and the freezing is recorded within ``FREEZE_RECORDED_WITHIN_DAYS``
  of its day; an old record is never frozen now. An embryo of an order is frozen only while the order is In progress
  and gives the months the client asked to store (``check_order_for_freezing()``); one of no order, when fresh.
* What was never recorded is said so, never invented (FR3.23).
"""
import os
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import HTTPException

STORAGE_YEARS = int(os.environ.get("OVULITE_EMBRYO_STORAGE_YEARS", "2"))
FREEZE_WITHIN_DAYS = 9  # DEC-192, proposed: an embryo is frozen by day 9 after its IVF (blastocysts on day 7 to 9)
FREEZE_RECORDED_WITHIN_DAYS = 7  # DEC-192, proposed: a freezing is typed in within a week of its day
OUT_OF_BANK = ("Thawed", "Transferred", "Discarded", "Released")
FAILED_THAW = "failed thaw"


def _name(embryo) -> str:
    """How a message names an embryo: its code (DEC-188), never its database number."""
    from app.services.embryo_codes import label

    return label(embryo)


def is_frozen(embryo) -> bool:
    return embryo.fresh_or_frozen == "Frozen" or embryo.status == "Frozen"


def thaw_of(db, embryo):
    from app.models.embryo_bank import EmbryoThaw

    return db.query(EmbryoThaw).filter(EmbryoThaw.embryo_id == embryo.embryo_id,
                                       EmbryoThaw.organization_id == embryo.organization_id).first()


FINAL = ("Transferred", "Discarded", "Released")  # FR3.7; Released FR3.15
RELEASABLE = ("In Culture", "Transferable", "Frozen", "Assigned")


def check_status_change(embryo, new_status: Optional[str]) -> None:
    """Refuse (409) a status change the bank's lifecycle does not allow (§3.12.3)."""
    old = embryo.status
    if new_status == old:
        return
    if old in FINAL:
        # SRS FR3.7 (Phase 4d): Transferred and Discarded are final. A transfer that is voided or moved frees its
        # embryo itself; nothing else changes them.
        raise HTTPException(409, f"The embryo is {old}, which is final (FR3.7).")
    if new_status == "Released":
        raise HTTPException(409, "An embryo becomes Released only by its release, which says when and where it went "
                                 "(FR3.15).")
    if new_status == "Thawed":
        raise HTTPException(409, "An embryo becomes Thawed only by its thaw record, which says when, who and whether "
                                 "it survived (FR3.20).")
    if old == "Thawed" and new_status == "Frozen":
        raise HTTPException(409, "A thawed embryo is never frozen again.")
    if new_status == "Frozen" and old is not None and not (old == "Assigned" and is_frozen(embryo)):
        # DEC-180: freezing records the day, how and the storage end; a status alone would leave them unrecorded.
        raise HTTPException(409, "An embryo becomes Frozen by its freezing record (the day, how and by whom), never by "
                                 "a status change: use Freeze.")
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
        raise HTTPException(409, f"Only an embryo in the bank is placed or moved; embryo {_name(embryo)} is "
                                 f"{embryo.status or 'not frozen'}.")
    if not is_frozen(embryo):
        # DEC-180: a fresh embryo is frozen first, which records its day and storage end; a straw does not freeze it.
        raise HTTPException(409, f"Embryo {_name(embryo)} is not frozen: freeze it first (its freezing records the "
                                 "day, how and the storage end), then place it.")
    place = db.query(StorageLocation).filter(StorageLocation.location_id == to_location_id,
                                             StorageLocation.organization_id == embryo.organization_id,
                                             StorageLocation.active.is_(True)).first()
    if place is None:
        raise HTTPException(422, "to_location_id does not identify an active storage location in your organization")
    if embryo.storage_location_id == place.location_id:
        raise HTTPException(409, f"Embryo {_name(embryo)} is already at {place.label}.")
    occupant = db.query(Embryo.embryo_id, Embryo.code).filter(Embryo.storage_location_id == place.location_id,
                                                              Embryo.embryo_id != embryo.embryo_id).first()
    if occupant is not None:
        raise HTTPException(409, f"{place.label} already holds embryo {_name(occupant)}; one embryo per straw.")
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


FREEZABLE = ("In Culture", "Transferable")


def freeze(db, embryo, freezing_date: date, method, technician_id, straw_label, notes) -> None:
    """Freeze a fresh embryo (DEC-180): the one way an embryo of the laboratory becomes Frozen.

    It records the day (after its IVF, not in the future, DR-5), how and by whom, and the straw's label; the storage
    end follows from its order (FR3.18), and an order that stores none of its embryos refuses it (storage 0 months).
    A thawed embryo is never frozen again, and one reserved for a planned transfer is not frozen under it. The embryo
    then waits in the bank, "location not recorded", until it is placed in a straw (``move()``)."""
    from app.models.planned_transfer import PlannedTransfer

    if embryo.status not in FREEZABLE or is_frozen(embryo) or thaw_of(db, embryo) is not None:
        why = ("a thawed embryo is never frozen again" if embryo.status == "Thawed" or thaw_of(db, embryo) is not None
               else "it is already frozen" if is_frozen(embryo) else f"it is {embryo.status or 'of no recorded status'}")
        raise HTTPException(409, f"Embryo {_name(embryo)} cannot be frozen: {why}. Only a fresh embryo in culture or "
                                 "ready to transfer is frozen.")
    if db.query(PlannedTransfer.planned_id).filter(PlannedTransfer.organization_id == embryo.organization_id,
                                                   PlannedTransfer.embryo_id == embryo.embryo_id,
                                                   PlannedTransfer.status == "Planned").first() is not None:
        raise HTTPException(409, f"Embryo {_name(embryo)} is reserved by a planned transfer: cancel the plan first "
                                 "(FR4.19).")
    check_fresh(db, embryo, freezing_date)
    check_order_for_freezing(db, embryo)
    embryo.fresh_or_frozen = "Frozen"
    embryo.status = "Frozen"
    embryo.freezing_date = freezing_date
    embryo.freezing_method = method
    embryo.frozen_by_technician_id = technician_id
    embryo.straw_label = (straw_label or "").strip() or embryo.code  # DEC-188: the straw says the embryo's code
    embryo.storage_end_date = None  # worked out again from this freezing
    if notes and notes.strip():
        embryo.notes = "\n".join(filter(None, [embryo.notes, f"Frozen {freezing_date}: {notes.strip()}"]))
    check_freezing_date(db, embryo)
    check_owner(db, embryo)


def made_on(db, embryo) -> Optional[date]:
    """The day an embryo was made: its IVF batch's date, else the day its record was made (DEC-192)."""
    from app.models.ivf_batch import IVFBatch

    if embryo.ivf_batch_id is not None:
        ivf = db.get(IVFBatch, embryo.ivf_batch_id)
        if ivf is not None and ivf.ivf_date is not None:
            return ivf.ivf_date
    return embryo.created_at.date() if embryo.created_at else _today()


def check_fresh(db, embryo, freezing_date: date) -> None:
    """DEC-192: an embryo is frozen while fresh, and the freezing is recorded soon after its day; never an old record."""
    from datetime import timedelta

    name = embryo.code or f"embryo {embryo.embryo_id}"
    made = made_on(db, embryo)
    if made is not None and freezing_date > made + timedelta(days=FREEZE_WITHIN_DAYS):
        raise HTTPException(422, f"{name} was made on {made:%d %b %Y}: an embryo is frozen while fresh, by day "
                                 f"{FREEZE_WITHIN_DAYS} ({made + timedelta(days=FREEZE_WITHIN_DAYS):%d %b %Y}). "
                                 "An older embryo is not frozen now.")
    if (_today() - freezing_date).days > FREEZE_RECORDED_WITHIN_DAYS:
        raise HTTPException(422, f"A freezing is recorded within {FREEZE_RECORDED_WITHIN_DAYS} days of its day; "
                                 f"{freezing_date:%d %b %Y} is {(_today() - freezing_date).days} days ago. An old record "
                                 "is not frozen now.")


def check_order_for_freezing(db, embryo) -> None:
    """DEC-192: an order's embryo is frozen only while the order is In progress and stores embryos (6 to 36 months)."""
    if embryo.order_line_id is None:
        return
    from app.models.client_order import ClientOrder, ClientOrderLine

    order = (db.query(ClientOrder).join(ClientOrderLine, ClientOrderLine.order_id == ClientOrder.order_id)
             .filter(ClientOrderLine.line_id == embryo.order_line_id,
                     ClientOrder.organization_id == embryo.organization_id).first())
    if order is None:
        return
    name = order.code or f"order {order.order_id}"
    if order.status != "In progress":
        raise HTTPException(409, f"Order {name} is {order.status}: its embryos are no longer frozen. Freezing is for an "
                                 "order still In progress whose client asked to store embryos.")
    if order.storage_months is None:
        raise HTTPException(409, f"Order {name} does not record how long the client wants embryos stored: set its "
                                 "storage (6 to 36 months) first.")
    if order.storage_months == 0:
        raise HTTPException(409, f"The client of order {name} asked for no storage (0 months): its embryos are not "
                                 "frozen. Change the order's storage first if the client now wants it.")


def thaw(db, embryo, thawed_at: datetime, survived: bool, technician_id, stage, grade, notes, user):
    """Record the embryo's thaw (FR3.20). Returns the thaw recorded."""
    from app.models.embryo_bank import EmbryoThaw

    earlier = thaw_of(db, embryo)
    if earlier is not None:
        raise HTTPException(409, f"Embryo {_name(embryo)} was thawed on {earlier.thawed_at:%Y-%m-%d}; an embryo is "
                                 "thawed once.")
    if not is_frozen(embryo) or embryo.status in ("Transferred", "Discarded"):
        raise HTTPException(409, f"Only a frozen embryo is thawed; embryo {_name(embryo)} is "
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


def release(db, embryo, released_on: date, released_to: str, notes: Optional[str]) -> None:
    """SRS FR3.15: the embryo goes to a client or is sold. It leaves the inventory (and its straw) and is final, but is
    not counted as discarded."""
    from app.models.planned_transfer import PlannedTransfer

    if embryo.status not in RELEASABLE:
        why = ("a thawed embryo is transferred or discarded" if embryo.status == "Thawed"
               else f"it is {embryo.status or 'of no recorded status'}")
        raise HTTPException(409, f"Embryo {_name(embryo)} cannot be released: {why} (FR3.15).")
    plan = db.query(PlannedTransfer.planned_id).filter(
        PlannedTransfer.organization_id == embryo.organization_id,
                                                    PlannedTransfer.embryo_id == embryo.embryo_id,
                                                    PlannedTransfer.status == "Planned").first()
    if plan is not None:
        raise HTTPException(409, f"Embryo {_name(embryo)} is reserved by a planned transfer: cancel the plan first "
                                 "(FR4.19, FR3.15).")
    if embryo.freezing_date and released_on < embryo.freezing_date:
        raise HTTPException(422, f"The release ({released_on}) is dated before the embryo's freezing "
                                 f"({embryo.freezing_date}).")
    embryo.status, embryo.released_on, embryo.released_to = "Released", released_on, released_to.strip()
    embryo.storage_location_id = None
    if notes and notes.strip():
        embryo.notes = "\n".join(filter(None, [embryo.notes, f"Released {released_on}: {notes.strip()}"]))


def _in_bank(db, organization_id: int, tank: Optional[str] = None, canister: Optional[str] = None):
    """The embryos in the bank (Frozen: never thawed, released, transferred or discarded), with their tank and
    canister, or None where no place is recorded."""
    from app.models.embryo import Embryo
    from app.models.embryo_bank import StorageLocation

    q = (db.query(Embryo, StorageLocation.tank, StorageLocation.canister)
         .outerjoin(StorageLocation, StorageLocation.location_id == Embryo.storage_location_id)
         .filter(Embryo.organization_id == organization_id, Embryo.status == "Frozen"))
    if tank is not None:
        q = q.filter(StorageLocation.tank == tank)
    if canister is not None:
        q = q.filter(StorageLocation.canister == canister)
    return q.all()


def bank_summary(db, organization_id: int) -> dict:
    """SRS FR3.22: the bank by tank, by owner and by donor x sire pairing, with the latest count of each tank."""
    from collections import Counter

    from app.models.client import Client
    from app.models.donor import Donor
    from app.models.sire import Sire

    rows = _in_bank(db, organization_id)
    tanks, owners, pairs = Counter(), Counter(), Counter()
    for embryo, tank, _ in rows:
        tanks[tank] += 1
        owners[embryo.owner_client_id] += 1
        pairs[(embryo.donor_id, embryo.sire_id)] += 1
    clients = dict(db.query(Client.client_id, Client.name).filter(Client.organization_id == organization_id))
    donors = dict(db.query(Donor.donor_id, Donor.tag_id).filter(Donor.organization_id == organization_id))
    sires = dict(db.query(Sire.sire_id, Sire.name).filter(Sire.organization_id == organization_id))
    order = lambda counter: sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0])))  # noqa: E731
    return {
        "in_bank": len(rows),
        "by_tank": [{"tank": t, "label": t or "No place recorded", "embryos": n} for t, n in order(tanks)],
        "by_owner": [{"client_id": c, "owner": clients.get(c) if c else "No owner recorded", "embryos": n}
                     for c, n in order(owners)],
        "by_pairing": [{"donor_id": d, "donor": donors.get(d) if d else "No single donor recorded",
                        "sire_id": s, "sire": sires.get(s) if s else "No sire recorded", "embryos": n}
                       for (d, s), n in order(pairs)],
        "note": "In the bank: embryos recorded Frozen, never thawed, released, transferred or discarded. Owners "
                "and pairings are as recorded on each embryo; nothing is inferred.",
    }


def record_count(db, organization_id: int, tank: str, canister: Optional[str], counted_on: date, counted: int,
                 notes: Optional[str], user):
    """SRS FR3.22: a physical count of a tank (or one canister), kept with the number the records hold there."""
    from app.models.embryo_bank import BankStockCount, StorageLocation

    places = db.query(StorageLocation.location_id).filter(StorageLocation.organization_id == organization_id,
                                                          StorageLocation.tank == tank)
    if canister is not None:
        places = places.filter(StorageLocation.canister == canister)
    if places.first() is None:
        where = f"tank {tank}" + (f", canister {canister}" if canister else "")
        raise HTTPException(422, f"No {where} is in the storage register: count a place the bank records.")
    ids = sorted(e.embryo_id for e, _, _ in _in_bank(db, organization_id, tank, canister))
    row = BankStockCount(organization_id=organization_id, tank=tank, canister=canister, counted_on=counted_on,
                         straws_counted=counted, straws_recorded=len(ids), recorded_embryo_ids=ids,
                         counted_by_user_id=user.user_id, notes=notes)
    db.add(row)
    return row


def stock_counts(db, organization_id: int) -> list[dict]:
    """Every count, newest first, with its difference from the records when it was counted."""
    from app.models.embryo_bank import BankStockCount
    from app.models.user import User

    rows = (db.query(BankStockCount, User.username).outerjoin(User, User.user_id == BankStockCount.counted_by_user_id)
            .filter(BankStockCount.organization_id == organization_id)
            .order_by(BankStockCount.counted_on.desc(), BankStockCount.count_id.desc()).all())
    return [{"count_id": c.count_id, "tank": c.tank, "canister": c.canister, "counted_on": c.counted_on,
             "straws_counted": c.straws_counted, "straws_recorded": c.straws_recorded,
             "difference": c.straws_counted - c.straws_recorded, "recorded_embryo_ids": c.recorded_embryo_ids,
             "counted_by": username, "notes": c.notes} for c, username in rows]


def check_transferable(db, embryo) -> None:
    """BR3.20: a frozen embryo is transferred only after its thaw is recorded; a Discarded one never is."""
    if embryo is None:
        return
    if embryo.status == "In Culture":
        # SRS FR4.2 (Phase 4d): an embryo is offered once the laboratory records it Transferable.
        raise HTTPException(409, f"Embryo {_name(embryo)} is still in culture: it is transferred once the "
                                 "laboratory records it Transferable (BR4.2).")
    if embryo.status == "Released":
        raise HTTPException(409, f"Embryo {_name(embryo)} was released to {embryo.released_to} on "
                                 f"{embryo.released_on} and cannot be transferred (FR3.15).")
    if embryo.status == "Discarded":
        reason = f" ({embryo.discarded_reason})" if embryo.discarded_reason else ""
        raise HTTPException(409, f"Embryo {_name(embryo)} is Discarded{reason} and cannot be transferred.")
    if is_frozen(embryo) and thaw_of(db, embryo) is None:
        raise HTTPException(409, f"Embryo {_name(embryo)} is frozen and has no thaw recorded. Record its thaw "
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
    from app.models.ivf_batch import IVFBatch

    if embryo.order_line_id is None and embryo.owner_client_id is None and embryo.ivf_batch_id is not None:
        with db.no_autoflush:  # DEC-172: the batch's order line, when the embryo names none
            embryo.order_line_id = db.query(IVFBatch.order_line_id).filter(
                IVFBatch.ivf_batch_id == embryo.ivf_batch_id, IVFBatch.organization_id == embryo.organization_id).scalar()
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
    months = order_storage_months(db, embryo)
    if months == 0 and is_frozen(embryo):
        raise HTTPException(422, "This embryo's order stores none of its embryos (storage 0 months): it is not frozen. "
                                 "Change the order's storage first if the client now wants it frozen.")
    if embryo.owner_client_id is not None and embryo.storage_end_date is None and embryo.freezing_date is not None:
        # SRS FR3.18: the order's own storage months where it has them, else the default years.
        embryo.storage_end_date = (add_months(embryo.freezing_date, months) if months
                                   else add_years(embryo.freezing_date, STORAGE_YEARS))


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


def order_storage_months(db, embryo) -> int | None:
    """The storage months of the order the embryo's order line belongs to, if that order sets them (FR3.18)."""
    if embryo.order_line_id is None:
        return None
    from app.models.client_order import ClientOrder, ClientOrderLine
    with db.no_autoflush:
        return (db.query(ClientOrder.storage_months).join(ClientOrderLine, ClientOrderLine.order_id == ClientOrder.order_id)
                .filter(ClientOrderLine.line_id == embryo.order_line_id,
                        ClientOrder.organization_id == embryo.organization_id).scalar())


def add_months(day: date, months: int) -> date:
    import calendar

    month = day.month - 1 + months
    year, month = day.year + month // 12, month % 12 + 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))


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
        "code": embryo.code, "straw_label": embryo.straw_label, "owner": owner, "owner_client_id": embryo.owner_client_id,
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
