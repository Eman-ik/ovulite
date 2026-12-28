"""The order's hand-offs, from one team to the next (owner, 10 December 2026; DEC-174, phase 3 of the order-driven flow).

After its first work (``order_start``), an order moves from team to team, and each next step is worked out from the
records, never stored:

- **IVM and IVF** (the laboratory): an OPU session serving the order has no IVF batch yet. Due on the OPU's day; overdue
  from the second day after it (the oocytes are matured for 18 to 30 hours, FR3.14). A session recorded with no usable
  oocyte (none recovered or viable, or none mature after its IVM) closes the step (DEC-180).
- **Embryos** (the laboratory): an IVF batch serving the order has no embryo recorded yet. Due on day 7 after the IVF;
  overdue after day 9. A batch recorded with none cleaved or no blastocyst closes the step (DEC-180).
- **Embryos in culture** (the laboratory): to mark ready, freeze or discard from day 7, overdue after day 9; **spare
  embryos** (the laboratory): the fresh ones beyond what an order that stores embryos still needs, to freeze by day 9
  (DEC-202).
- **Recipients** (the veterinarians): while the order's oocytes or embryos are in the laboratory, as many as it needs,
  evaluated for it; from the round's first day, overdue the day before its transfer is expected (DEC-202).
- **Planned transfer** (the veterinarians): an embryo of the order reserved for a recipient; due on the plan's day,
  overdue 2 days after it (DEC-202).
- **Transfer** (the veterinarians, who are also the ET team): embryos of the order are Transferable (fresh) or Thawed.
  Due on day 7 after their IVF (a thawed one on its thaw's day); overdue the day after.

The days are proposed, like ``lab_timing``'s, until the vet team confirms them.

The confirmed pregnancies not handed to the client yet are the administrators' step (DEC-181): the handover, recorded
on the order. The order's follow-up (DEC-176, ``order_follow_up``) adds its steps here too: a shortfall for the administrators to
choose how it is made up, the frozen embryos for the veterinarians to thaw and transfer, another OPU for the team,
embryos left over without storage for the laboratory to discard and the administrators to tell the client of, and the
bank's storage ends for the laboratory (the administrators' too once ended).

A step is the work of a team: the order's chosen person when they belong to that team and their account is active
(DEC-202), else everyone in it. The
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
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.ivm_batch import IVMBatch
from app.models.order_delivery import OrderDelivery
from app.models.opu_session import OPUSession
from app.models.recipient import Recipient
from app.models.recipient_evaluation import RecipientEvaluation
from app.models.user import User
from app.services import order_follow_up as fu
from app.services import opu_lines, order_ending, order_progress, order_recipients
from app.services.embryo_bank import FREEZE_WITHIN_DAYS
from app.services.embryo_codes import label as embryo_label
from app.services.field_rules import STALE_AFTER_DAYS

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
START_OVERDUE_AFTER = 2  # days after the day an order waits to be started from (DEC-202)
INSEMINATE_OVERDUE_AFTER = 21  # days after the last insemination or check: a cow's next heat (DEC-202)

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
    handed = dict(db.query(OrderDelivery.order_id, func.count(OrderDelivery.delivery_id))
                  .filter(OrderDelivery.organization_id == org).group_by(OrderDelivery.order_id).all())
    read: dict[int, dict] = {}

    def progress(o: ClientOrder) -> dict:  # each order's progress, worked out once and the open orders' together (DEC-203)
        if not read:
            read.update(order_progress.progress_of(db, list({**orders, o.order_id: o}.values()), org))
        if o.order_id not in read:
            read[o.order_id] = order_progress.progress(db, o, org)
        return read[o.order_id]

    out = _handoffs(db, org, today, orders, left, handed, progress) if orders else []
    out += _follow_up(db, org, today, every, left, handed, progress)

    # The names the rows show.
    clients = dict(db.query(Client.client_id, Client.name).filter(
        Client.organization_id == org, Client.client_id.in_({r["client_id"] for r in out} or {0})))
    people = {u.user_id: u for u in db.query(User).filter(
        User.organization_id == org, User.user_id.in_({r["assigned_to_id"] for r in out if r["assigned_to_id"]} or {0}))}
    for r in out:
        r["client_name"] = clients.get(r["client_id"])
        person = people.get(r["assigned_to_id"])
        if person is not None and not person.active:  # DEC-202: a closed account rings no bell: the team's work again
            person = r["assigned_to_id"] = None
        if person is not None and person.role not in TEAMS[r["team"]]:  # another team's step is not the chosen person's (DEC-203)
            person = r["assigned_to_id"] = None
        r["assigned_to_name"] = (person.full_name or person.username) if person else None
        r["assigned_to_role"] = person.role if person else None
    out.sort(key=lambda r: (r["state"] != "overdue", r["due_on"] or today, r["order_id"]))
    return out


def _needed(order: ClientOrder, p: dict, planned: int) -> Optional[int]:
    """DEC-202: how many more embryos the order needs transferred, beyond the confirmed pregnancies, those awaiting a
    check and the embryos planned for a recipient; None when the order does not say how many it wants."""
    if order.status != "In progress" or order.pregnancies_ordered is None or not order.delivered_basis:
        return None
    coming = (p["delivered"] or 0) + p["awaiting_confirmation"] + p["awaiting_result"] + planned
    return max(order.pregnancies_ordered - coming, 0)


def _all_handed(order: ClientOrder, handed: dict[int, int]) -> bool:
    return bool(order.pregnancies_ordered) and handed.get(order.order_id, 0) >= order.pregnancies_ordered


def _culture(orders, lines, today: date, embryos: list[Embryo]) -> list[dict]:
    """DEC-202: embryos still In Culture are the laboratory's to assess from day 7: each is marked Transferable, frozen or
    discarded. Left so, no one was told and the order waited for ever (the review of 20 December)."""
    groups: dict[tuple[int, int], list[Embryo]] = {}
    for e in embryos:
        groups.setdefault((e.order_line_id, e.ivf_batch_id or 0), []).append(e)
    out = []
    for (line_id, batch_id), group in groups.items():
        ivf = group[0].ivf_batch.ivf_date if group[0].ivf_batch else None
        due_on = ivf + timedelta(days=EMBRYOS_DUE) if ivf else None
        n = len(group)
        out.append(_row(orders, lines[line_id], "culture", f"culture:{line_id}:{batch_id}",
                        f"{fu.plural(n, 'embryo')} in culture to assess",
                        f"{_names(group)}{f', IVF of {day(ivf)}' if ivf else ''}: mark each ready to transfer, freeze it "
                        f"or discard it. An embryo is frozen by day {FREEZE_WITHIN_DAYS}, and the order waits for these.",
                        "Laboratory", due_on, _state(today, due_on, EMBRYOS_OVERDUE_AFTER - EMBRYOS_DUE),
                        f"/embryos/{group[0].embryo_id}", count=n))
    return out


def _names(embryos: list[Embryo]) -> str:
    return ", ".join(embryo_label(e) for e in embryos[:4]) + (" and more" if len(embryos) > 4 else "")


def _spare(order: ClientOrder, today: date, fresh: list[tuple[date, Embryo]], ready: int, needed: int) -> dict:
    """DEC-202: the fresh embryos beyond what the order needs, the laboratory's to freeze while they still can be: due
    from day 7, overdue on day 9, the last day an embryo is frozen; after it, to discard."""
    fresh = [x for x in fresh if x[0] + timedelta(days=FREEZE_WITHIN_DAYS) >= today] or fresh  # those still in time first
    n = min(ready - needed, len(fresh))
    made = min(d for d, _ in fresh)
    last = made + timedelta(days=FREEZE_WITHIN_DAYS)
    embryos = [e for _, e in fresh]
    if today > last:
        title, what = f"{fu.plural(n, 'spare embryo')} to discard", (
            f"The last day to freeze was {day(last)} (day {FREEZE_WITHIN_DAYS}): discard those no longer wanted.")
    else:
        title, what = f"{fu.plural(n, 'spare embryo')} to freeze", (
            f"Freeze by {day(last)} (day {FREEZE_WITHIN_DAYS}); after it an embryo can no longer be frozen." + (
                "" if order.storage_months else " The order does not say how long to store: an administrator sets it first."))
    due_on = made + timedelta(days=TRANSFER_DUE)
    return _order_row(order, "freeze", f"freeze:{order.order_id}", title,
                      f"{ready} ready ({_names(embryos)}), {needed} needed for the order. {what}", "Laboratory", due_on,
                      _state(today, due_on, FREEZE_WITHIN_DAYS - TRANSFER_DUE - 1),
                      f"/embryos/{embryos[0].embryo_id}", count=n, assigned=None)


def _recipients(db: Session, org: int, today: date, orders, lines, rounds: dict[int, tuple[date, date]], needs) -> list[dict]:
    """DEC-202: while an order's oocytes or embryos are in the laboratory, the veterinarians prepare its recipients: as
    many as it needs, evaluated for it (not Not Recommended) since a week before the round began. Told only on day 7,
    when the embryos were ready, they had no time to synchronise one. ``rounds`` is each order's round: the day it
    began and the day its transfer is expected; overdue the day before that."""
    out: list[dict] = []
    ids = [i for i, line in lines.items() if line.order_id in rounds]
    evaluated: dict[int, dict[int, bool]] = {}
    for line_id, cow, on, eligibility in db.query(
            RecipientEvaluation.order_line_id, RecipientEvaluation.recipient_id, RecipientEvaluation.evaluation_date,
            RecipientEvaluation.eligibility).filter(
            RecipientEvaluation.organization_id == org, RecipientEvaluation.order_line_id.in_(ids or [0])).order_by(
            RecipientEvaluation.evaluation_date, RecipientEvaluation.evaluation_id):
        order_id = lines[line_id].order_id
        if on >= rounds[order_id][0] - timedelta(days=7):
            evaluated.setdefault(order_id, {})[cow] = eligibility != "Not Recommended"  # her latest word counts
    used: dict[int, set[int]] = {}
    for line_id, cow in db.query(ETTransfer.order_line_id, ETTransfer.recipient_id).filter(
            ETTransfer.organization_id == org, ETTransfer.order_line_id.in_(ids or [0])):
        used.setdefault(lines[line_id].order_id, set()).add(cow)
    for order_id, (began, expected) in rounds.items():
        o = orders[order_id]
        needed = needs(o)
        if not needed:
            continue
        good = {cow for cow, ok in evaluated.get(order_id, {}).items() if ok} - used.get(order_id, set())
        short = needed - len(good)
        if short <= 0:
            continue
        breed = f" {o.recipient_breed}" if o.recipient_breed else ""
        out.append(_order_row(o, "recipients", f"recipients:{order_id}", f"{fu.plural(short, 'recipient')} to prepare",
                              f"The transfer is expected about {day(expected)}: {fu.plural(needed, f'{breed} recipient'.strip())} "
                              f"needed, {len(good)} evaluated for this order. Evaluate each on her page, naming the order.",
                              "Veterinarians", began, _state(today, began, (expected - began).days - 2),
                              f"/matching?order={order_id}", count=short))
    return out


def _handoffs(db: Session, org: int, today: date, orders: dict[int, ClientOrder], leftover: dict[int, dict],
              handed: dict[int, int], progress) -> list[dict]:
    lines = {line.line_id: line for line in db.query(ClientOrderLine).filter(
        ClientOrderLine.organization_id == org, ClientOrderLine.order_id.in_(list(orders)))}
    if not lines:
        return []
    out: list[dict] = []

    # IVF: an OPU session of the order with no IVF batch.
    # DEC-206: a pooled session serves its own line and each donor's; another order's line is done by a batch for it.
    sessions = (db.query(OPUSession).filter(OPUSession.organization_id == org, opu_lines.serving(list(lines))).all())
    batch_lines: dict[int, set] = {}
    for opu, batch_line in db.query(IVFBatch.opu_id, IVFBatch.order_line_id).filter(
            IVFBatch.organization_id == org, IVFBatch.opu_id.in_([s.opu_id for s in sessions] or [0])):
        batch_lines.setdefault(opu, set()).add(batch_line)
    with_ivm = {opu for (opu,) in db.query(IVMBatch.opu_id).filter(
        IVMBatch.organization_id == org, IVMBatch.opu_id.in_([s.opu_id for s in sessions] or [0]))}
    failed = fu.no_usable_oocytes(db, org, [s.opu_id for s in sessions])  # DEC-180: closed, nothing to fertilize
    waiting: list[tuple] = []  # (session, line) still to be fertilized for that line's order
    for s in sessions:
        if s.opu_id in failed:
            continue
        served = opu_lines.lines_of(s)
        others = set(served) - {s.order_line_id}
        for line_id in served:
            own = line_id == s.order_line_id
            # The session's own line is done by any batch of it but one for the other orders pooled into it.
            done = batch_lines.get(s.opu_id, set()) - others if own else batch_lines.get(s.opu_id, set()) & {line_id}
            if line_id not in lines or done:
                continue
            waiting.append((s, line_id))
            out.append(_row(orders, lines[line_id], "ivf", f"ivf:{s.opu_id}" if own else f"ivf:{s.opu_id}:{line_id}",
                            "IVM and IVF to record",
                            f"OPU of {day(s.opu_date)}, {s.donor_label or 'donor not recorded'}: no IVF batch "
                            f"{'yet' if own else 'for this order yet (the session is pooled with another order)'}. "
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
    in_culture = {b for (b,) in db.query(Embryo.ivf_batch_id).filter(
        Embryo.organization_id == org, Embryo.ivf_batch_id.in_(with_embryos or [0]), Embryo.status == "In Culture")}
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

    # DEC-202: each order's round still in the laboratory: (the day it began, the day its transfer is expected).
    rounds: dict[int, tuple[date, date]] = {}
    expected = [(lines[line_id].order_id, s.opu_date, s.opu_date + timedelta(days=TRANSFER_DUE + 1))
                for s, line_id in waiting if s.opu_date]
    expected += [(lines[b.order_line_id].order_id, b.ivf_date, b.ivf_date + timedelta(days=TRANSFER_DUE))
                 for b in batches if b.ivf_batch_id not in no_embryo and b.ivf_date
                 and (b.ivf_batch_id not in with_embryos or b.ivf_batch_id in in_culture)]
    for order_id, began, when in sorted(expected, key=lambda x: x[2], reverse=True):
        rounds[order_id] = (began, when)  # the soonest one, kept last

    # Transfer: embryos of the order ready to go to a recipient; on an order without storage, never those left over
    # after its transfer, which are the laboratory's to discard (DEC-178).
    left = {e["embryo_id"] for i in orders if i in leftover for e in leftover[i]["embryos"]}
    # DEC-202: an embryo planned for a recipient is its own step, on the plan's day, until its transfer is saved.
    plans = fu.planned(db, org, list(lines))
    for plan, e in plans:
        tag = plan.recipient.tag_id if plan.recipient else "the recipient"
        thaw = e.status == "Frozen"
        out.append(_row(orders, lines[e.order_line_id], "planned", f"planned:{plan.planned_id}",
                        f"Planned transfer to {'carry out: thaw first' if thaw else 'record'}",
                        f"{embryo_label(e)} for recipient {tag}, planned on {day(plan.planned_date)}"
                        f"{'. It is frozen: thaw it, then record the transfer' if thaw else ''}. "
                        "Plans changed? Cancel the plan on the worklist.", "Veterinarians", plan.planned_date,
                        _state(today, plan.planned_date, STALE_AFTER_DAYS),
                        f"/embryos/bank?embryo={e.embryo_id}" if thaw else
                        f"/transfers/new?embryo={e.embryo_id}&recipient={plan.recipient_id}"))
    left |= {e.embryo_id for _, e in plans}
    # DEC-202: embryos In Culture are the laboratory's to assess. An order all handed over has its own step for them.
    running = [i for i, line in lines.items() if not _all_handed(orders[line.order_id], handed)]
    out += _culture(orders, lines, today, [e for e in (
        db.query(Embryo).filter(Embryo.organization_id == org, Embryo.order_line_id.in_(running or [0]),
                                Embryo.status == "In Culture").order_by(Embryo.embryo_id)) if e.embryo_id not in left])
    ready = [e for e in (db.query(Embryo).filter(Embryo.organization_id == org, Embryo.order_line_id.in_(list(lines)),
                                                 Embryo.status.in_(("Transferable", "Thawed")))
                         .order_by(Embryo.embryo_id).all()) if e.embryo_id not in left]
    thawed = {e: t.date() for e, t in db.query(EmbryoThaw.embryo_id, EmbryoThaw.thawed_at).filter(
        EmbryoThaw.organization_id == org, EmbryoThaw.embryo_id.in_([e.embryo_id for e in ready] or [0]))}
    by_line: dict[int, list[Embryo]] = {}
    for e in ready:
        by_line.setdefault(e.order_line_id, []).append(e)
    # DEC-202: on an order that stores embryos, the fresh ones beyond what it needs are the laboratory's to freeze, and
    # the veterinarians are asked only for those needed.
    needs: dict[int, int] = {}
    for_lab: set[int] = set()

    def needed_by(o: ClientOrder) -> Optional[int]:
        return _needed(o, progress(o), sum(1 for _, e in plans if lines[e.order_line_id].order_id == o.order_id))

    # Once embryos are ready the transfer is asked for itself, and Matching lists who can take them.
    waiting = {i: r for i, r in rounds.items() if i not in {lines[x].order_id for x in by_line}
               and not _all_handed(orders[i], handed)}
    out += _recipients(db, org, today, orders, lines, waiting, needed_by)
    for order_id in {lines[i].order_id for i in by_line}:
        o = orders[order_id]
        if o.storage_months == 0 or _all_handed(o, handed):
            continue
        needed = needed_by(o)
        if needed is None:
            continue
        needs[order_id] = needed
        here = [e for e in ready if lines[e.order_line_id].order_id == order_id]
        fresh = sorted(((e.ivf_batch.ivf_date, e) for e in here if e.status == "Transferable" and e.ivf_batch is not None
                        and e.ivf_batch.ivf_date is not None), key=lambda x: (x[0], x[1].embryo_id))
        if fresh and len(here) > needed:
            out.append(_spare(o, today, fresh, len(here), needed))
            for_lab |= {e.embryo_id for _, e in fresh}
    for line_id, embryos in by_line.items():
        needed = needs.get(lines[line_id].order_id)
        if needed == 0:  # the fresh ones are the laboratory's; a thawed one is never frozen again, so still to transfer
            embryos = [e for e in embryos if e.embryo_id not in for_lab]
            if not embryos:
                continue
        days = []
        for e in embryos:
            if e.embryo_id in thawed:
                days.append(thawed[e.embryo_id])
            elif e.ivf_batch is not None and e.ivf_batch.ivf_date is not None:
                days.append(e.ivf_batch.ivf_date + timedelta(days=TRANSFER_DUE))
        due_on = min(days) if days else None
        n = len(embryos)
        out.append(_row(orders, lines[line_id], "transfer", f"transfer:{line_id}", "Embryos to transfer",
                        f"{n} embryo{'s' if n != 1 else ''} ready ({_names(embryos)})."
                        f"{f' The order needs {needed} more; the laboratory is asked to freeze the rest.' if needed is not None and needed < n else ''}",
                        "Veterinarians", due_on,
                        _state(today, due_on, TRANSFER_OVERDUE_AFTER), f"/transfers/new?embryo={embryos[0].embryo_id}",
                        count=n))
    return out


def _follow_up(db: Session, org: int, today: date, orders: dict[int, ClientOrder],
               leftover: dict[int, dict], handed: dict[int, int], progress) -> list[dict]:
    """DEC-176: a shortfall and its remedy, embryos left over without storage, and the bank's storage ends; DEC-192:
    an order whose pregnancies are all handed over, its embryos still in the laboratory or the order to complete."""
    out: list[dict] = []
    for o in orders.values():
        # The order's progress, read once for its handover and its shortfall (which reads it itself only when the
        # order's work has begun, as an order begun here has).
        # DEC-202: an order made here and not started the next day is named to the administrators until it is started,
        # cancelled or given its first record. An imported one (it names its sheet) is not.
        if o.status == "New" and o.source_reference is None and o.created_at and o.created_at.date() < today:
            made = o.created_at.date()
            out.append(_order_row(o, "not_started", f"not_started:{o.order_id}", "Order not started",
                                  f"Made on {day(made)}: until it is started no one is asked to do its first work. Start "
                                  "it on its page, or cancel it.", "Administrators", made + timedelta(days=1),
                                  _state(today, made + timedelta(days=1), START_OVERDUE_AFTER), f"/orders/{o.order_id}",
                                  assigned=None))
        ended_on = o.updated_at.date() if o.updated_at else None
        if o.status in order_ending.ENDINGS and ended_on and (today - ended_on).days <= fu.ENDED_NOTICE_DAYS:
            # DEC-206 (#15): the order ended while the laboratory was working on it. The work goes on without the order
            # (its IVF batch and embryos are saved with no order); the laboratory is told, never refused.
            left = fu.lab_work_left(db, o, org, ended_on)
            if left:
                first = left[0]
                link = f"/opu/{first['id']}" if first["kind"] == "opu" else f"/lab/manage?edit={first['id']}"
                said = "; ".join(x["text"] for x in left[:3]) + ("; and more" if len(left) > 3 else "")
                out.append(_order_row(o, "ended", f"ended:{o.order_id}", f"Order {o.status.lower()}: its laboratory work "
                                      "goes on without it", f"{said[0].upper()}{said[1:]}. Record what follows as usual: "
                                      "it is saved with no order.", "Laboratory", ended_on, "due", link,
                                      count=len(left), assigned=None))
        gone: list[str] = []
        if handed.get(o.order_id) and o.status in ("In progress", "Completed", "Closed"):
            # DEC-206 (#12): a pregnancy handed over whose check was corrected since is no longer confirmed.
            gone = progress(o)["handed_not_confirmed"]
            if gone:
                names = ", ".join(gone[:3]) + (" and more" if len(gone) > 3 else "")
                out.append(_order_row(o, "unconfirmed", f"unconfirmed:{o.order_id}",
                                      f"{fu.plural(len(gone), 'handover')} no longer confirmed",
                                      f"{names}: handed over, but its checks no longer confirm the pregnancy. Correct the "
                                      "check, or void the handover with the reason.", "Administrators", today, "due",
                                      f"/orders/{o.order_id}", count=len(gone), assigned=None))
        begun = o.status == "In progress" and o.delivered_basis and o.started_at is not None
        p = progress(o) if begun else None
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
                                      f"ordered; {fu.plural(sf['frozen'], 'frozen embryo')} of the order in the bank"
                                      f"{', and ' + str(sf['client_frozen']) + ' more of the client' if sf['client_frozen'] else ''}. "
                                      "Choose: frozen embryos or another OPU.", "Administrators", today, "due",
                                      f"/orders/{o.order_id}", count=sf["short"], assigned=None))
            elif sf and sf["plan"] == "Another insemination":
                out.append(_inseminate(o, sf, progress(o), today))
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
            elif not listed and not gone and (progress(o)["delivered"] or 0) >= o.pregnancies_ordered:
                # Ready only as the completion itself would allow it: confirmed now, not only handed over (#12).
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


def _inseminate(order: ClientOrder, sf: dict, p: dict, today: date) -> dict:
    """DEC-202: the cows an insemination order still needs, after its first and after one found not pregnant. Due from the
    last insemination or check on; overdue after a cow's next heat has passed. The form opens on the line still short."""
    lines = {line.line_id: line for line in order.lines}
    days, running = [], {}
    for row in p["lines"]:
        for r in row["records"]:
            days += [date.fromisoformat(d) for d in (r["date"], r["first_check_on"], r["second_check_on"]) if d]
            if r["state"] in ("delivered", "awaiting", "pregnant"):
                running[row["line_id"]] = running.get(row["line_id"], 0) + 1
    short = [i for i in sorted(lines) if running.get(i, 0) < (lines[i].quantity or 1)]
    line_id = (short or sorted(lines))[0]
    due_on = max(days) if days else today
    n = sf["short"]
    return {**_order_row(order, "inseminate", f"inseminate:{order.order_id}",
                         f"{'Another cow' if n == 1 else f'{n} more cows'} to inseminate",
                         f"The order's inseminations can give {sf['on_the_way']} of the {sf['ordered']} pregnancies "
                         f"ordered: {'one is' if n == 1 else f'{n} are'} still needed.", "Veterinarians", due_on,
                         _state(today, due_on, INSEMINATE_OVERDUE_AFTER),
                         f"/insemination?new=1&order={order.order_id}&line={line_id}&day={today.isoformat()}", count=n),
            "line_id": line_id}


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
