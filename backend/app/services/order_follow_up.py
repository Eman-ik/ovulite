"""An order's follow-up (owner, 10 December 2026; DEC-176, phase 4 part 2 of the order-driven flow).

Worked out from the records, like the hand-offs (``order_handoffs``), never stored:

* **A shortfall.** An order In progress whose running work cannot give the pregnancies ordered: the confirmed ones,
  those pregnant awaiting the confirming check, those awaiting a first result and the embryos ready to transfer or
  reserved by a planned transfer (DEC-202) fall short of the number ordered, and no work is still in the laboratory (an OPU with no IVF, an IVF with no embryo, an
  embryo in culture). A round that ended in the laboratory with nothing to go on is not waiting (DEC-180): an OPU
  recorded with no oocyte recovered or none viable, or matured with none mature, and an IVF batch recorded with none
  cleaved or no blastocyst. Its step closes, and the shortfall can be made up at once. The administrators are asked to choose how it is made up (``choose()``): **Frozen embryos** (the
  veterinarians are asked to thaw and transfer the order's frozen embryos) or **Another OPU** (a new round on its day,
  for the person chosen; its IVF, embryos and transfer follow as hand-offs). A choice stands while it can still serve:
  frozen embryos remain, or the new OPU is not recorded yet. An order for insemination has one remedy, another cow
  inseminated: nothing is chosen, and the veterinarians are asked for it (DEC-202; it was once offered an OPU, which no
  insemination line can take).
* **Embryos left over without storage.** On an order whose storage is 0 months (not frozen), the fresh embryos of an
  IVF batch still in the laboratory the day after the batch's last transfer. The laboratory is asked to discard them
  (``discard_leftovers()``, one click, the reason written for it) and the administrators to tell the client, with a
  message ready (``tell()`` records that they did).
* **The bank's storage ends.** An order's frozen embryos whose storage ends within 30 days: the laboratory's; once it
  has ended, the administrators' too (the bell rings for them on what is overdue).

The days are proposed, like the hand-offs', until the vet team confirms them.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.ivm_batch import IVMBatch
from app.models.opu_session import OPUSession
from app.models.planned_transfer import PlannedTransfer
from app.models.user import User
from app.services import embryo_bank, opu_lines, order_progress, order_start

PLANS = ("Frozen embryos", "Another OPU")
LEFTOVER_PREFIX = "Client: no storage"
FRESH = ("In Culture", "Transferable")
READY = ("Transferable", "Thawed")
STORAGE_WARNING_DAYS = 30
# Proposed (DEC-176), until the vet team confirms them.
FROZEN_OVERDUE_AFTER = 7  # days after the choice
DISCARD_OVERDUE_AFTER = 1  # days after the leftovers appear
TELL_OVERDUE_AFTER = 2


def day(d: Optional[date]) -> str:
    return f"{d.day} {d:%b %Y}" if d else "an unrecorded day"


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _line_ids(db: Session, order: ClientOrder, org: int) -> list[int]:
    return [i for (i,) in db.query(ClientOrderLine.line_id).filter(ClientOrderLine.order_id == order.order_id,
                                                                   ClientOrderLine.organization_id == org)]


def _embryos(db: Session, org: int, line_ids: list[int], statuses) -> list[Embryo]:
    if not line_ids:
        return []
    return (db.query(Embryo).filter(Embryo.organization_id == org, Embryo.order_line_id.in_(line_ids),
                                    Embryo.status.in_(statuses)).order_by(Embryo.embryo_id).all())


def client_frozen(db: Session, order: ClientOrder, org: int) -> list[Embryo]:
    """The client's own frozen embryos that no order holds and no planned transfer reserves, of the order's breeds when
    both are recorded, the first storage to end first: they can make up its shortfall too (the owner, 20 December;
    DEC-201). An embryo of another order is that order's, and never offered here."""
    if order.client_id is None or not _embryo_lines(db, order, org):
        return []
    planned = db.query(PlannedTransfer.embryo_id).filter(PlannedTransfer.organization_id == org,
                                                         PlannedTransfer.status == "Planned")
    rows = (db.query(Embryo).filter(Embryo.organization_id == org, Embryo.status == "Frozen",
                                    Embryo.owner_client_id == order.client_id, Embryo.order_line_id.is_(None),
                                    Embryo.embryo_id.notin_(planned)).all())

    def fits(asked: Optional[str], animal) -> bool:
        return not asked or animal is None or not animal.breed or (
            animal.breed.strip().casefold() == asked.strip().casefold())

    return sorted((e for e in rows if fits(order.donor_breed, e.donor) and fits(order.sire_breed, e.sire)),
                  key=lambda e: (e.storage_end_date or date.max, e.embryo_id))


def _embryo_lines(db: Session, order: ClientOrder, org: int) -> list[ClientOrderLine]:
    """The order's lines an embryo can serve: all but those for insemination."""
    return (db.query(ClientOrderLine).filter(ClientOrderLine.order_id == order.order_id,
                                             ClientOrderLine.organization_id == org,
                                             ClientOrderLine.purpose.is_distinct_from("Insemination"))
            .order_by(ClientOrderLine.line_id).all())


def _take_for_order(db: Session, order: ClientOrder, org: int, embryos: list[Embryo]) -> None:
    """The client's embryos become the order's: each on the line of its donor and sire, else of its donor, else the
    first. Its thaw and transfer then count for the order as any embryo of it (``follow_embryo()``)."""
    lines = _embryo_lines(db, order, org)
    for e in embryos:
        own = max(lines, key=lambda x: ((e.donor_id is not None and x.donor_id == e.donor_id) * 2
                                        + (e.sire_id is not None and x.sire_id == e.sire_id)))
        e.order_line_id = own.line_id


def planned(db: Session, org: int, line_ids: list[int]) -> list[tuple[PlannedTransfer, Embryo]]:
    """The open planned transfers of the order's embryos, soonest first (DEC-202): each is on its way to a recipient, a
    fresh one marked Assigned, a frozen or thawed one held by its plan."""
    if not line_ids:
        return []
    return (db.query(PlannedTransfer, Embryo).join(Embryo, Embryo.embryo_id == PlannedTransfer.embryo_id)
            .filter(PlannedTransfer.organization_id == org, PlannedTransfer.status == "Planned",
                    Embryo.organization_id == org, Embryo.order_line_id.in_(line_ids))
            .order_by(PlannedTransfer.planned_date, PlannedTransfer.planned_id).all())


# ── A shortfall ─────────────────────────────────────────────────────────────────────────────────────────────────────

def _another_opu_pending(db: Session, order: ClientOrder, org: int, line_ids: list[int]) -> bool:
    """The new round is chosen and no OPU session serving the order is dated on or after the day it was chosen (the
    OPU's own day, not the time it was typed in: the database's clock and the server's may differ)."""
    if order.shortfall_plan != "Another OPU" or order.shortfall_planned_at is None:
        return False
    return not line_ids or db.query(OPUSession.opu_id).filter(
        OPUSession.organization_id == org, opu_lines.serving(line_ids),
        OPUSession.opu_date >= order.shortfall_planned_at.date()).first() is None


# ── Rounds that end in the laboratory with nothing to go on (DEC-180) ───────────────────────────────────────────────

def no_usable_oocytes(db: Session, org: int, session_ids: list[int]) -> set[int]:
    """The OPU sessions that give no IVF, from their records: no oocyte recovered or none viable (recorded 0), or
    matured with none mature (every IVM batch of the session recorded 0 mature). Not recorded is not 0."""
    if not session_ids:
        return set()
    out = {s for (s,) in db.query(OPUSession.opu_id).filter(
        OPUSession.organization_id == org, OPUSession.opu_id.in_(session_ids),
        or_(OPUSession.oocytes_recovered == 0, OPUSession.viable_oocytes == 0))}
    matured: dict[int, list] = {}
    for opu, mature in db.query(IVMBatch.opu_id, IVMBatch.mature_oocytes_out).filter(
            IVMBatch.organization_id == org, IVMBatch.opu_id.in_(session_ids)):
        matured.setdefault(opu, []).append(mature)
    out |= {opu for opu, counts in matured.items() if counts and all(c == 0 for c in counts)}
    return out


def no_embryos(db: Session, org: int, batch_ids: list[int]) -> set[int]:
    """The IVF batches that give no embryo, from their records: none cleaved, or no blastocyst (recorded 0)."""
    if not batch_ids:
        return set()
    return {b for (b,) in db.query(IVFBatch.ivf_batch_id).filter(
        IVFBatch.organization_id == org, IVFBatch.ivf_batch_id.in_(batch_ids),
        or_(IVFBatch.cleaved_embryos == 0, IVFBatch.blastocysts == 0))}


ENDED_NOTICE_DAYS = 14  # DEC-206: the laboratory is told for two weeks after an order ends while its work goes on
ENDED_WORK_SINCE_DAYS = 21  # DEC-206: work begun this long before the ending counts as under way


def lab_work_left(db: Session, order: ClientOrder, org: int, ended: date) -> list[dict]:
    """DEC-206 (#15): the order's laboratory work under way when it was cancelled or closed: an OPU session with no IVF
    batch, an IVF batch with no embryo recorded (a recorded 0 ends either, as for the order's own steps)."""
    line_ids = [line.line_id for line in order.lines]
    if not line_ids:
        return []
    since = ended - timedelta(days=ENDED_WORK_SINCE_DAYS)
    sessions = db.query(OPUSession).filter(OPUSession.organization_id == org, opu_lines.serving(line_ids),
                                           OPUSession.opu_date >= since).all()
    session_ids = [s.opu_id for s in sessions]
    batches = {b.ivf_batch_id: b for b in db.query(IVFBatch).filter(
        IVFBatch.organization_id == org, IVFBatch.order_line_id.in_(line_ids), IVFBatch.ivf_date >= since)}
    if session_ids:
        batches.update({b.ivf_batch_id: b for b in db.query(IVFBatch).filter(
            IVFBatch.organization_id == org, IVFBatch.opu_id.in_(session_ids))})
    fertilized = {b.opu_id for b in batches.values()}
    over = no_usable_oocytes(db, org, session_ids)
    out = [{"kind": "opu", "id": s.opu_id, "text": f"the OPU session of {day(s.opu_date)} has no IVF batch yet"}
           for s in sessions if s.opu_id not in fertilized and s.opu_id not in over]
    with_embryos = {b for (b,) in db.query(Embryo.ivf_batch_id).filter(
        Embryo.ivf_batch_id.in_(list(batches))).distinct()} if batches else set()
    none_made = no_embryos(db, org, list(batches))
    out += [{"kind": "ivf", "id": b.ivf_batch_id, "text": f"the IVF batch of {day(b.ivf_date)} has no embryos recorded yet"}
            for b in batches.values() if b.ivf_batch_id not in with_embryos and b.ivf_batch_id not in none_made]
    return out


def ended_rounds(db: Session, org: int, line_ids: list[int]) -> int:
    """How many of the order's OPU sessions and IVF batches ended with nothing to go on."""
    if not line_ids:
        return 0
    sessions = [s for (s,) in db.query(OPUSession.opu_id).filter(OPUSession.organization_id == org,
                                                                 opu_lines.serving(line_ids))]
    batches = [b for (b,) in db.query(IVFBatch.ivf_batch_id).filter(IVFBatch.organization_id == org,
                                                                    IVFBatch.order_line_id.in_(line_ids))]
    return len(no_usable_oocytes(db, org, sessions)) + len(no_embryos(db, org, batches))


def _lab_busy(db: Session, org: int, line_ids: list[int]) -> bool:
    """Work of the order still in the laboratory, whose embryos may yet make up the number."""
    if not line_ids:
        return False
    if _embryos(db, org, line_ids, ("In Culture",)):
        return True
    sessions = [s for (s,) in db.query(OPUSession.opu_id).filter(OPUSession.organization_id == org,
                                                                 opu_lines.serving(line_ids))]
    with_batch = {s for (s,) in db.query(IVFBatch.opu_id).filter(IVFBatch.organization_id == org,
                                                                 IVFBatch.opu_id.in_(sessions or [0]))}
    if set(sessions) - with_batch - no_usable_oocytes(db, org, sessions):  # DEC-180: a failed OPU is not waiting
        return True
    batches = [b for (b,) in db.query(IVFBatch.ivf_batch_id).filter(IVFBatch.organization_id == org,
                                                                    IVFBatch.order_line_id.in_(line_ids))]
    with_embryos = {b for (b,) in db.query(Embryo.ivf_batch_id).filter(Embryo.organization_id == org,
                                                                       Embryo.ivf_batch_id.in_(batches or [0]))}
    return bool(set(batches) - with_embryos - no_embryos(db, org, batches))


def _served(db: Session, org: int, line_ids: list[int]) -> bool:
    """Whether any record serves the order's lines yet: an OPU session, an IVF batch, an embryo, a transfer or an
    insemination."""
    if not line_ids:
        return False
    from app.models.insemination import InseminationCycle

    for model in (OPUSession, IVFBatch, Embryo, ETTransfer, InseminationCycle):
        if db.query(model).filter(model.organization_id == org, model.order_line_id.in_(line_ids)).first() is not None:
            return True
    return False


def shortfall(db: Session, order: ClientOrder, org: int, p: Optional[dict] = None,
              left_over: Optional[dict] = None) -> Optional[dict]:
    """How many pregnancies the order's running work cannot give, and how it is being made up; None when none.
    ``p`` is the order's progress and ``left_over`` its ``leftovers()``, when the caller has read them already."""
    if order.status != "In progress" or order.pregnancies_ordered is None or not order.delivered_basis:
        return None
    line_ids = _line_ids(db, order, org)
    if not _served(db, org, line_ids):
        return None  # nothing done for it yet: its first work is still to come, nothing can fall short (DEC-178)
    lines = db.query(ClientOrderLine).filter(ClientOrderLine.line_id.in_(line_ids)).all()
    kind = order_start.kind_of(lines)
    if order_start.unstarted(db, org, lines):
        return None  # a donor's first OPU is still to come (DEC-180): its embryos may yet make up the number
    p = p or order_progress.progress(db, order, org)
    left = {e["embryo_id"] for e in (left_over or leftovers(db, order, org, date.today()))["embryos"]}
    reserved = {e.embryo_id for _, e in planned(db, org, line_ids)}  # DEC-202: planned for a recipient, on their way
    ready = len([e for e in _embryos(db, org, line_ids, READY) if e.embryo_id not in left | reserved])
    potential = (p["delivered"] or 0) + p["awaiting_confirmation"] + p["awaiting_result"] + ready + len(reserved)
    short = order.pregnancies_ordered - potential
    if short <= 0:
        return None
    frozen = [e for e in _embryos(db, org, line_ids, ("Frozen",)) if e.embryo_id not in reserved]
    another = _another_opu_pending(db, order, org, line_ids)
    busy = _lab_busy(db, org, line_ids)
    if kind == "Insemination":  # DEC-202: one remedy, another cow inseminated: nothing to choose, the veterinarians' step
        frozen, another = [], False
    plan = ("Another insemination" if kind == "Insemination" else
            "Frozen embryos" if order.shortfall_plan == "Frozen embryos" and frozen else
            "Another OPU" if another else None)
    return {"short": short, "ordered": order.pregnancies_ordered, "on_the_way": potential, "ready": ready,
            "planned": len(reserved),
            "frozen": len(frozen), "client_frozen": 0 if kind == "Insemination" else len(client_frozen(db, order, org)),
            "first_frozen_id": frozen[0].embryo_id if frozen else None,
            "laboratory_busy": busy, "ended_rounds": ended_rounds(db, org, line_ids),
            "plan": plan, "another_opu_on": order.another_opu_on if another else None,
            "needs_choice": plan is None and not busy}


def choose(db: Session, order: ClientOrder, plan: str, opu_on: Optional[date], for_id: Optional[int],
           user: User) -> None:
    """An administrator's choice of how a shortfall is made up."""
    sf = shortfall(db, order, user.organization_id)
    if sf is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This order is not short: its running work can still give the "
                                                      "pregnancies ordered")
    if sf["plan"] == "Another insemination":
        raise HTTPException(status.HTTP_409_CONFLICT, "This order is for insemination: it is made up by inseminating "
                                                      "another cow, which the veterinarians are already asked to record")
    if sf["laboratory_busy"] and plan == "Another OPU":
        raise HTTPException(status.HTTP_409_CONFLICT, "Work of this order is still in the laboratory; its embryos may "
                                                      "make up the number. Plan another OPU once they are recorded.")
    if plan == "Frozen embryos":
        if not sf["frozen"] and not sf["client_frozen"]:
            raise HTTPException(status.HTTP_409_CONFLICT, "This order and its client have no frozen embryos in the bank "
                                                          "that it can use")
        # The order's own first, then only as many of the client's as it is still short by (DEC-201).
        wanted = max(sf["short"] - sf["frozen"], 0)
        _take_for_order(db, order, user.organization_id, client_frozen(db, order, user.organization_id)[:wanted])
        opu_on, for_id = None, None
    else:
        if opu_on is None:
            raise HTTPException(422, "Give the day of the new OPU")
        order_start.check_plan(db, order, opu_on, for_id)
    order.shortfall_plan = plan
    order.shortfall_planned_at = datetime.now(timezone.utc).replace(tzinfo=None)
    order.shortfall_planned_by_id = user.user_id
    order.another_opu_on = opu_on
    order.another_opu_for_id = for_id


# ── Embryos left over without storage ───────────────────────────────────────────────────────────────────────────────

def _last_transfer(db: Session, org: int, batch_ids: set[int]) -> dict[int, date]:
    """Each IVF batch's last transfer day (of any of its embryos)."""
    if not batch_ids:
        return {}
    return dict(db.query(Embryo.ivf_batch_id, func.max(ETTransfer.et_date))
                .join(ETTransfer, ETTransfer.embryo_id == Embryo.embryo_id)
                .filter(Embryo.organization_id == org, ETTransfer.organization_id == org,
                        Embryo.ivf_batch_id.in_(batch_ids), ETTransfer.et_date.isnot(None))
                .group_by(Embryo.ivf_batch_id).all())


def leftovers(db: Session, order: ClientOrder, org: int, today: date) -> dict:
    """The fresh embryos left over on an order without storage, and whether the client is still to be told."""
    if order.storage_months != 0:
        return {"embryos": [], "to_tell": 0, "since": None}
    line_ids = _line_ids(db, order, org)
    fresh = [e for e in _embryos(db, org, line_ids, FRESH) if e.ivf_batch_id is not None]
    discarded = [e for e in _embryos(db, org, line_ids, ("Discarded",))
                 if (e.discarded_reason or "").startswith(LEFTOVER_PREFIX) and e.ivf_batch_id is not None]
    last = _last_transfer(db, org, {e.ivf_batch_id for e in fresh + discarded})
    left = [(e, last[e.ivf_batch_id]) for e in fresh if e.ivf_batch_id in last and today > last[e.ivf_batch_id]]
    gone = [(e, last.get(e.ivf_batch_id)) for e in discarded]
    told = order.leftover_told_on
    untold = [(e, since) for e, since in left + gone if since is not None and (told is None or told <= since)]
    return {"embryos": [{"embryo_id": e.embryo_id, "since": since, "status": e.status} for e, since in left],
            "to_tell": len(untold), "since": max((s for _, s in untold), default=None)}


def message(order: ClientOrder, n: int) -> str:
    """The message the administrator sends the client (the owner's words, 10 December)."""
    return (f"Order {order.code or order.order_id}: you chose no embryo storage, so we discard your remaining "
            f"{plural(n, 'embryo')} left after the transfer. Ovulite")


def discard_leftovers(db: Session, order: ClientOrder, embryo_ids: list[int], user: User, today: date) -> int:
    """The laboratory discards the embryos left over, in one step, the reason written for it."""
    left = {r["embryo_id"] for r in leftovers(db, order, user.organization_id, today)["embryos"]}
    if not left:
        raise HTTPException(status.HTTP_409_CONFLICT, "No embryo of this order is left over to discard")
    stray = [i for i in embryo_ids if i not in left]
    if stray:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Embryo #{stray[0]} is not one left over on this order: "
                            "open the order again")
    reason = f"{LEFTOVER_PREFIX}, {order.code or f'order {order.order_id}'}"
    for embryo in db.query(Embryo).filter(Embryo.embryo_id.in_(embryo_ids),
                                          Embryo.organization_id == user.organization_id):
        embryo_bank.check_status_change(embryo, "Discarded")
        embryo.status = "Discarded"
        embryo.discarded_reason = reason
        embryo_bank.leave_bank_if_out(embryo)
    return len(embryo_ids)


def tell(db: Session, order: ClientOrder, user: User, today: date, way: str, text: str) -> None:
    """The client told, with how and the words sent (DEC-187): an earlier telling's words stay in the audit trail."""
    if not leftovers(db, order, user.organization_id, today)["to_tell"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "There is nothing to tell the client about left-over embryos")
    order.leftover_told_on = today
    order.leftover_told_by_id = user.user_id
    order.leftover_told_way = way
    order.leftover_told_text = text


# ── The bank's storage ends ─────────────────────────────────────────────────────────────────────────────────────────

def storage_ending(db: Session, org: int, today: date) -> dict[tuple[int, date], list[Embryo]]:
    """The orders' frozen embryos whose storage ends within 30 days (or has ended), by order and end day: one order's
    embryos may end on different days, and a step must not call them all ended when only some are."""
    rows = (db.query(Embryo, ClientOrderLine.order_id)
            .join(ClientOrderLine, ClientOrderLine.line_id == Embryo.order_line_id)
            .filter(Embryo.organization_id == org, ClientOrderLine.organization_id == org, Embryo.status == "Frozen",
                    Embryo.storage_end_date.isnot(None),
                    Embryo.storage_end_date <= today + timedelta(days=STORAGE_WARNING_DAYS))
            .order_by(Embryo.storage_end_date, Embryo.embryo_id).all())
    out: dict[tuple[int, date], list[Embryo]] = {}
    for embryo, order_id in rows:
        out.setdefault((order_id, embryo.storage_end_date), []).append(embryo)
    return out


# ── For the order's page ────────────────────────────────────────────────────────────────────────────────────────────

def for_the_order(db: Session, order: ClientOrder, user: User, p: dict, admin: bool) -> dict:
    org, today = user.organization_id, date.today()
    left = leftovers(db, order, org, today)
    n_tell = left["to_tell"]
    teller = db.get(User, order.leftover_told_by_id) if order.leftover_told_by_id else None
    client = order.client
    return {
        "shortfall": shortfall(db, order, org, p),
        "leftover": {
            "embryos": left["embryos"], "to_tell": n_tell, "since": left["since"],
            "told_on": order.leftover_told_on,
            "told_by": (teller.full_name or teller.username) if teller else None,
            "told_way": order.leftover_told_way,
            "told_text": order.leftover_told_text if admin else None,
            "message": message(order, n_tell) if n_tell else None,
            # Contact details are the administrators' (DEC-94).
            "client_phone": client.contact_phone if admin and client else None,
            "client_email": client.contact_email if admin and client else None,
        } if order.storage_months == 0 else None,
    }
