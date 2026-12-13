"""The order's hand-offs, from one team to the next (owner, 10 December 2026; DEC-174, phase 3 of the order-driven flow).

After its first work (``order_start``), an order moves from team to team, and each next step is worked out from the
records, never stored:

- **IVM and IVF** (the laboratory): an OPU session serving the order has no IVF batch yet. Due on the OPU's day; overdue
  from the second day after it (the oocytes are matured for 18 to 30 hours, FR3.14). A session recorded with no usable
  oocyte (none recovered or viable, or none mature after its IVM) closes the step (DEC-180).
- **Embryos** (the laboratory): an IVF batch serving the order has no embryo recorded yet. Due on day 7 after the IVF;
  overdue after day 9. A batch recorded with none cleaved or no blastocyst closes the step (DEC-180).
- **Transfer** (the veterinarians, who are also the ET team): embryos of the order are Transferable (fresh) or Thawed.
  Due on day 7 after their IVF (a thawed one on its thaw's day); overdue the day after.

The days are proposed, like ``lab_timing``'s, until the vet team confirms them.

The confirmed pregnancies not handed to the client yet are the administrators' step (DEC-181): the handover, recorded
on the order. The order's follow-up (DEC-176, ``order_follow_up``) adds its steps here too: a shortfall for the administrators to
choose how it is made up, the frozen embryos for the veterinarians to thaw and transfer, another OPU for the team,
embryos left over without storage for the laboratory to discard and the administrators to tell the client of, and the
bank's storage ends for the laboratory (the administrators' too once ended).

A step is the work of a team: the order's chosen person when they belong to that team, else everyone in it. The
worklist lists every step of the team for its members, and all of them for administrators; the bell rings for the
step's people, and for the administrators once it is overdue (``for_the_bell``).

A transfer of an order's embryo serves the order's line and its client (``follow_embryo``), and a recipient whose
recorded breed is not the one the order asks for is refused (``check_recipient_breed``): the transfer form shows only
the recipients of that breed (the owner's option A).
"""
from __future__ import annotations

import copy
import threading
import time
from datetime import date, timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.audit_event import AuditEvent
from app.models.client import Client
from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.embryo_bank import EmbryoThaw
from app.models.ivf_batch import IVFBatch
from app.models.ivm_batch import IVMBatch
from app.models.order_delivery import OrderDelivery
from app.models.opu_session import OPUSession
from app.models.recipient import Recipient
from app.models.user import User
from app.services import order_follow_up as fu
from app.services import order_ending, order_progress, order_recipients
from app.services.embryo_codes import label as embryo_label

ADMINISTRATORS = ("admin", "organization_admin")
LABORATORY = ("embryologist",)
VETERINARIANS = ("veterinarian", "et team")
TEAMS = {"Laboratory": LABORATORY, "Veterinarians": VETERINARIANS, "Administrators": ADMINISTRATORS,
         "Team": ADMINISTRATORS + VETERINARIANS + LABORATORY}  # the team: an OPU is the vets' and recorded by the lab
OPEN = ("New", "In progress")

# Proposed (DEC-174), until the vet team confirms them.
IVF_OVERDUE_AFTER = 1  # days after the OPU
EMBRYOS_DUE = 7  # days after the IVF
EMBRYOS_OVERDUE_AFTER = 9
TRANSFER_DUE = 7  # days after the IVF, for a fresh embryo
TRANSFER_OVERDUE_AFTER = 1  # days after its due day

# The steps are worked out again only when a record changes (``_fingerprint``) or the day turns, and at most every
# _CACHE_SECONDS: the bell asks for them on every screen, and working them out reads every order (PLAN P1 item 10).
# The time limit also bounds the one case the audit trail's highest id can miss: two saves committed in the reverse
# order of their audit rows' ids.
_CACHE_SECONDS = 120
_cache: dict[int, tuple[tuple, float, list[dict]]] = {}
_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


def day(d: date) -> str:
    """A day as the screens write it: 10 Dec 2026."""
    return f"{d.day} {d:%b %Y}"


def _state(today: date, due_on: Optional[date], overdue_after: int) -> str:
    if due_on is None:
        return "due"
    if today > due_on + timedelta(days=overdue_after):
        return "overdue"
    return "due" if today >= due_on else "upcoming"


def _open_orders(db: Session, org: int) -> dict[int, ClientOrder]:
    return {o.order_id: o for o in db.query(ClientOrder).filter(ClientOrder.organization_id == org,
                                                                ClientOrder.status.in_(OPEN))}


def steps(db: Session, org: int, today: date) -> list[dict]:
    """Every next step of the orders, worked out from the records; reused until a record changes (``_cached``)."""
    key = _fingerprint(db, today)
    with _locks_guard:
        lock = _locks.setdefault(org, threading.Lock())
    with lock:
        hit = _cache.get(org)
        if hit and hit[0] == key and time.monotonic() - hit[1] < _CACHE_SECONDS:
            return copy.deepcopy(hit[2])
        out = _steps(db, org, today)
        _cache[org] = (key, time.monotonic(), copy.deepcopy(out))
        return out


def _fingerprint(db: Session, today: date) -> tuple:
    """Changes with every change of a record the steps read: each is in ``audit.AUDITED_TABLES``, whose every insert,
    edit and delete writes an audit row (``audit._write_audit_rows``), and with the day (a step falls due or overdue)."""
    return db.query(func.max(AuditEvent.audit_id)).scalar(), today


def _steps(db: Session, org: int, today: date) -> list[dict]:
    every = {o.order_id: o for o in db.query(ClientOrder).filter(ClientOrder.organization_id == org)}
    orders = {i: o for i, o in every.items() if o.status in OPEN}
    # The embryos left over on each order without storage, read once for every step that needs them.
    left = {i: fu.leftovers(db, o, org, today) for i, o in every.items() if o.storage_months == 0}
    out = _handoffs(db, org, today, orders, left) if orders else []
    out += _follow_up(db, org, today, every, left)

    # The names the rows show.
    clients = dict(db.query(Client.client_id, Client.name).filter(
        Client.organization_id == org, Client.client_id.in_({r["client_id"] for r in out} or {0})))
    people = {u.user_id: u for u in db.query(User).filter(
        User.organization_id == org, User.user_id.in_({r["assigned_to_id"] for r in out if r["assigned_to_id"]} or {0}))}
    for r in out:
        r["client_name"] = clients.get(r.pop("client_id"))
        person = people.get(r["assigned_to_id"])
        r["assigned_to_name"] = (person.full_name or person.username) if person else None
        r["assigned_to_role"] = person.role if person else None
    out.sort(key=lambda r: (r["state"] != "overdue", r["due_on"] or today, r["order_id"]))
    return out


def _handoffs(db: Session, org: int, today: date, orders: dict[int, ClientOrder], leftover: dict[int, dict]) -> list[dict]:
    lines = {line.line_id: line for line in db.query(ClientOrderLine).filter(
        ClientOrderLine.organization_id == org, ClientOrderLine.order_id.in_(list(orders)))}
    if not lines:
        return []
    out: list[dict] = []

    # IVF: an OPU session of the order with no IVF batch.
    sessions = (db.query(OPUSession).filter(OPUSession.organization_id == org,
                                            OPUSession.order_line_id.in_(list(lines))).all())
    with_batch = {opu for (opu,) in db.query(IVFBatch.opu_id).filter(
        IVFBatch.organization_id == org, IVFBatch.opu_id.in_([s.opu_id for s in sessions] or [0]))}
    with_ivm = {opu for (opu,) in db.query(IVMBatch.opu_id).filter(
        IVMBatch.organization_id == org, IVMBatch.opu_id.in_([s.opu_id for s in sessions] or [0]))}
    failed = fu.no_usable_oocytes(db, org, [s.opu_id for s in sessions])  # DEC-180: closed, nothing to fertilize
    for s in sessions:
        if s.opu_id in with_batch or s.opu_id in failed:
            continue
        out.append(_row(orders, lines[s.order_line_id], "ivf", f"ivf:{s.opu_id}", "IVM and IVF to record",
                        f"OPU of {day(s.opu_date)}, {s.donor_label or 'donor not recorded'}: no IVF batch yet. "
                        "None usable? Record 0 mature oocytes on its IVM, which closes this step.",
                        "Laboratory", s.opu_date, _state(today, s.opu_date, IVF_OVERDUE_AFTER),
                        # DEC-178: straight to the form, this session chosen: its IVF once its IVM is recorded.
                        f"/lab/manage?ivf_opu={s.opu_id}" if s.opu_id in with_ivm else f"/lab/oocytes?opu={s.opu_id}"))

    # Embryos: an IVF batch of the order with no embryo recorded.
    batches = (db.query(IVFBatch).filter(IVFBatch.organization_id == org,
                                         IVFBatch.order_line_id.in_(list(lines))).all())
    with_embryos = {b for (b,) in db.query(Embryo.ivf_batch_id).filter(
        Embryo.organization_id == org, Embryo.ivf_batch_id.in_([b.ivf_batch_id for b in batches] or [0]))}
    no_embryo = fu.no_embryos(db, org, [b.ivf_batch_id for b in batches])  # DEC-180: closed, none developed
    for b in batches:
        if b.ivf_batch_id in with_embryos or b.ivf_batch_id in no_embryo:
            continue
        due_on = b.ivf_date + timedelta(days=EMBRYOS_DUE) if b.ivf_date else None
        when = f"IVF of {day(b.ivf_date)}" if b.ivf_date else "IVF (date not recorded)"
        out.append(_row(orders, lines[b.order_line_id], "embryos", f"embryos:{b.ivf_batch_id}", "Embryos to record",
                        f"{when}, batch {b.ivf_batch_id}: no embryo recorded yet (day {EMBRYOS_DUE}). None developed? "
                        "Record 0 blastocysts on the batch, which closes this step.", "Laboratory",
                        due_on, _state(today, due_on, EMBRYOS_OVERDUE_AFTER - EMBRYOS_DUE),
                        f"/lab/batches/{b.ivf_batch_id}"))

    # Transfer: embryos of the order ready to go to a recipient; on an order without storage, never those left over
    # after its transfer, which are the laboratory's to discard (DEC-178).
    left = {e["embryo_id"] for i in orders if i in leftover for e in leftover[i]["embryos"]}
    ready = [e for e in (db.query(Embryo).filter(Embryo.organization_id == org, Embryo.order_line_id.in_(list(lines)),
                                                 Embryo.status.in_(("Transferable", "Thawed")))
                         .order_by(Embryo.embryo_id).all()) if e.embryo_id not in left]
    thawed = {e: t.date() for e, t in db.query(EmbryoThaw.embryo_id, EmbryoThaw.thawed_at).filter(
        EmbryoThaw.organization_id == org, EmbryoThaw.embryo_id.in_([e.embryo_id for e in ready] or [0]))}
    by_line: dict[int, list[Embryo]] = {}
    for e in ready:
        by_line.setdefault(e.order_line_id, []).append(e)
    for line_id, embryos in by_line.items():
        days = []
        for e in embryos:
            if e.embryo_id in thawed:
                days.append(thawed[e.embryo_id])
            elif e.ivf_batch is not None and e.ivf_batch.ivf_date is not None:
                days.append(e.ivf_batch.ivf_date + timedelta(days=TRANSFER_DUE))
        due_on = min(days) if days else None
        n = len(embryos)
        out.append(_row(orders, lines[line_id], "transfer", f"transfer:{line_id}", "Embryos to transfer",
                        f"{n} embryo{'s' if n != 1 else ''} ready ({', '.join(embryo_label(e) for e in embryos[:4])}"
                        f"{' and more' if n > 4 else ''}).", "Veterinarians", due_on,
                        _state(today, due_on, TRANSFER_OVERDUE_AFTER), f"/transfers/new?embryo={embryos[0].embryo_id}",
                        count=n))
    return out


def _follow_up(db: Session, org: int, today: date, orders: dict[int, ClientOrder],
               leftover: dict[int, dict]) -> list[dict]:
    """DEC-176: a shortfall and its remedy, embryos left over without storage, and the bank's storage ends; DEC-192:
    an order whose pregnancies are all handed over, its embryos still in the laboratory or the order to complete."""
    out: list[dict] = []
    handed = dict(db.query(OrderDelivery.order_id, func.count(OrderDelivery.delivery_id))
                  .filter(OrderDelivery.organization_id == org).group_by(OrderDelivery.order_id).all())
    for o in orders.values():
        # The order's progress, read once for its handover and its shortfall (which reads it itself only when the
        # order's work has begun, as an order begun here has).
        begun = o.status == "In progress" and o.delivered_basis and o.started_at is not None
        p = order_progress.progress(db, o, org) if begun else None
        if begun:
            # DEC-181: the confirmed pregnancies not handed to the client yet (a loss recorded after it aside), for an
            # order begun in this system (Start order, or its first line or record); one imported In progress is not.
            confirmed = [r for line in p["lines"] for r in line["records"]
                         if r["state"] == "delivered" and r["delivery_id"] is None and not r["delivered_then_lost"]]
            if confirmed:
                n = len(confirmed)
                out.append(_order_row(o, "handover", f"handover:{o.order_id}",
                                      f"{n} confirmed {'pregnancy' if n == 1 else 'pregnancies'} to hand over",
                                      f"Confirmed ({o.delivered_basis.lower()}): {', '.join(r['label'] for r in confirmed[:3])}"
                                      f"{' and more' if n > 3 else ''}. Record the handover to the client on the order.",
                                      "Administrators", today, "due", f"/orders/{o.order_id}", count=n, assigned=None))
        if o.status == "In progress":
            sf = fu.shortfall(db, o, org, p, leftover.get(o.order_id))
            if sf and sf["needs_choice"]:
                out.append(_order_row(o, "shortfall", f"shortfall:{o.order_id}", f"Order short by {sf['short']}",
                                      f"The running work gives {sf['on_the_way']} of the {sf['ordered']} pregnancies "
                                      f"ordered; {fu.plural(sf['frozen'], 'frozen embryo')} of the order in the bank. "
                                      "Choose: frozen embryos or another OPU.", "Administrators", today, "due",
                                      f"/orders/{o.order_id}", count=sf["short"], assigned=None))
            elif sf and sf["plan"] == "Frozen embryos":
                n = min(sf["short"], sf["frozen"])
                due_on = o.shortfall_planned_at.date() if o.shortfall_planned_at else today
                out.append(_order_row(o, "frozen", f"frozen:{o.order_id}", f"Thaw and transfer {fu.plural(n, 'frozen embryo')}",
                                      f"The order is short by {sf['short']}; the administrator chose its frozen embryos.",
                                      "Veterinarians", due_on, _state(today, due_on, fu.FROZEN_OVERDUE_AFTER),
                                      f"/embryos/bank?embryo={sf['first_frozen_id']}", count=n))
            elif sf and sf["plan"] == "Another OPU":
                due_on = sf["another_opu_on"]
                out.append(_order_row(o, "opu", f"opu:{o.order_id}", "Another OPU to record",
                                      f"The order is short by {sf['short']}: a new round, OPU planned on {day(due_on)}.",
                                      "Team", due_on, _state(today, due_on, 0), f"/orders/{o.order_id}",
                                      assigned=o.another_opu_for_id))
        if o.status == "In progress" and o.pregnancies_ordered and handed.get(o.order_id, 0) >= o.pregnancies_ordered:
            # DEC-192: what was ordered is handed over. Embryos still in the laboratory are transferred, frozen or
            # discarded first (those left over without storage are the discard step's below); then it is completed.
            listed = {e["embryo_id"] for e in leftover.get(o.order_id, {}).get("embryos", [])}
            remaining = [r for r in order_ending.in_laboratory(db, o, org) if r["embryo_id"] not in listed]
            if remaining:
                n = len(remaining)
                names = ", ".join(r["code"] or f"embryo {r['embryo_id']}" for r in remaining[:3]) + (" and more" if n > 3 else "")
                keep = (f"freeze it (the client asked for {o.storage_months} months of storage) or discard it"
                        if o.storage_months else "discard it (the client asked for no storage)")
                out.append(_order_row(o, "remaining", f"remaining:{o.order_id}",
                                      f"{fu.plural(n, 'embryo')} to freeze or discard",
                                      f"All {o.pregnancies_ordered} ordered are handed over; {names} still in the "
                                      f"laboratory: {keep}. A thawed one is discarded. Then the order is completed.",
                                      "Laboratory", today, "due", f"/embryos/{remaining[0]['embryo_id']}", count=n,
                                      assigned=None))
            elif not listed:
                out.append(_order_row(o, "complete", f"complete:{o.order_id}", "Order ready to complete",
                                      f"All {o.pregnancies_ordered} ordered are handed over and no embryo of the order "
                                      "is left in the laboratory: mark it Completed.", "Administrators", today, "due",
                                      f"/orders/{o.order_id}", assigned=None))
        if o.storage_months == 0:
            left = leftover[o.order_id]
            if left["embryos"]:
                since = min(r["since"] for r in left["embryos"])
                n = len(left["embryos"])
                out.append(_order_row(o, "discard", f"discard:{o.order_id}", f"{fu.plural(n, 'embryo')} to discard",
                                      f"No storage on this order: left over after the transfer of {day(since)}.",
                                      "Laboratory", since + timedelta(days=1),
                                      _state(today, since + timedelta(days=1), fu.DISCARD_OVERDUE_AFTER),
                                      f"/orders/{o.order_id}", count=n, assigned=None))
            if left["to_tell"]:
                due_on = left["since"] + timedelta(days=1)
                out.append(_order_row(o, "tell", f"tell:{o.order_id}", "Tell the client: embryos discarded",
                                      f"{fu.plural(left['to_tell'], 'embryo')} left over without storage; the message is "
                                      "ready on the order.", "Administrators", due_on,
                                      _state(today, due_on, fu.TELL_OVERDUE_AFTER), f"/orders/{o.order_id}",
                                      count=left["to_tell"], assigned=None))
    for (order_id, ends), embryos in fu.storage_ending(db, org, today).items():
        o = orders.get(order_id)
        if o is None:
            continue
        due_on = ends - timedelta(days=fu.STORAGE_WARNING_DAYS)
        n = len(embryos)
        out.append(_order_row(o, "storage", f"storage:{order_id}:{ends.isoformat()}",
                              f"Storage {'ended' if ends < today else 'ends'} for {fu.plural(n, 'frozen embryo')}",
                              f"Storage {'ended' if ends < today else 'ends'} on {day(ends)}: ask the client to renew, "
                              "take them back or discard them.", "Laboratory", due_on,
                              _state(today, due_on, fu.STORAGE_WARNING_DAYS), f"/embryos/bank?embryo={embryos[0].embryo_id}",
                              count=n, assigned=None))
    return out


def _row(orders, line, step, key, title, detail, team, due_on, state, link, count=None) -> dict:
    return {**_order_row(orders[line.order_id], step, key, title, detail, team, due_on, state, link, count),
            "line_id": line.line_id}


_ORDER_PERSON = object()


def _order_row(order, step, key, title, detail, team, due_on, state, link, count=None, assigned=_ORDER_PERSON) -> dict:
    """A step of the order (no one line); it is the order's chosen person's unless another is named."""
    return {"key": key, "order_id": order.order_id, "code": order.code, "client_id": order.client_id,
            "line_id": None, "step": step, "title": title, "detail": detail, "team": team,
            "due_on": due_on, "state": state, "link": link, "count": count,
            "assigned_to_id": order.assigned_to_id if assigned is _ORDER_PERSON else assigned}


def _theirs(row: dict, user: User) -> bool:
    """The step is this person's: the order's chosen person if they are of the step's team, else the whole team."""
    team = TEAMS[row["team"]]
    if row["assigned_to_id"] is not None and row["assigned_to_role"] in team:
        return row["assigned_to_id"] == user.user_id
    return user.role in team


def for_worklist(db: Session, org: int, today: date, user: User) -> list[dict]:
    """The steps of the person's team (every step for an administrator), each marked when it is theirs."""
    admin = user.role in ADMINISTRATORS
    return [{**r, "for_me": _theirs(r, user)} for r in steps(db, org, today)
            if admin or user.role in TEAMS[r["team"]]]


def for_the_bell(db: Session, org: int, today: date, user: User) -> list[dict]:
    """The steps that ring this person's bell: their own, and every overdue one for an administrator."""
    admin = user.role in ADMINISTRATORS
    out = []
    for r in steps(db, org, today):
        if _theirs(r, user):
            why = "for you" if r["assigned_to_id"] == user.user_id else f"for the {r['team'].lower()}"
        elif admin and r["state"] == "overdue":
            whose = r["assigned_to_name"] if r["assigned_to_role"] in TEAMS[r["team"]] else None
            why = f"for {whose or 'the ' + r['team'].lower()}, overdue"
        else:
            continue
        out.append({**r, "why": why})
    return out


# ── The transfer of an order's embryo ────────────────────────────────────────────────────────────────────────────────

def _order_of_embryo(db: Session, embryo_id, org: int) -> tuple[Optional[Embryo], Optional[ClientOrder]]:
    if embryo_id is None:
        return None, None
    embryo = db.query(Embryo).filter(Embryo.embryo_id == embryo_id, Embryo.organization_id == org).first()
    if embryo is None or embryo.order_line_id is None:
        return embryo, None
    order = (db.query(ClientOrder).join(ClientOrderLine, ClientOrderLine.order_id == ClientOrder.order_id)
             .filter(ClientOrderLine.line_id == embryo.order_line_id, ClientOrder.organization_id == org).first())
    return embryo, order


def check_recipient_breed(db: Session, embryo_id, recipient_id, org: int) -> None:
    """An order's embryo goes to a recipient of the breed the order asks for. A recipient whose breed is not recorded
    is not refused: the records cannot say."""
    if embryo_id is None or recipient_id is None:
        return
    _, order = _order_of_embryo(db, embryo_id, org)
    if order is None or not order.recipient_breed:
        return
    recipient = db.query(Recipient).filter(Recipient.recipient_id == recipient_id,
                                           Recipient.organization_id == org).first()
    refusal = order_recipients.breed_refusal(order, recipient)  # the same rule for an evaluation and a plan (DEC-184)
    if refusal:
        raise HTTPException(422, refusal)


def follow_embryo(db: Session, transfer, org: int) -> None:
    """A transfer of an order's embryo serves the embryo's order line, and its client, unless it names its own (a
    transfer written for another client serves none of this order's lines)."""
    embryo, order = _order_of_embryo(db, transfer.embryo_id, org)
    if order is None or transfer.client_id not in (None, order.client_id):
        return
    if transfer.order_line_id is None:
        transfer.order_line_id = embryo.order_line_id
    if transfer.client_id is None:
        transfer.client_id = order.client_id

