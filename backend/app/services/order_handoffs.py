"""The order's hand-offs, from one team to the next (owner, 10 December 2026; DEC-174, phase 3 of the order-driven flow).

After its first work (``order_start``), an order moves from team to team, and each next step is worked out from the
records, never stored:

- **IVM and IVF** (the laboratory): an OPU session serving the order has no IVF batch yet. Due on the OPU's day; overdue
  from the second day after it (the oocytes are matured for 18 to 30 hours, FR3.14).
- **Embryos** (the laboratory): an IVF batch serving the order has no embryo recorded yet. Due on day 7 after the IVF;
  overdue after day 9.
- **Transfer** (the veterinarians, who are also the ET team): embryos of the order are Transferable (fresh) or Thawed.
  Due on day 7 after their IVF (a thawed one on its thaw's day); overdue the day after.

The days are proposed, like ``lab_timing``'s, until the vet team confirms them.

A step is the work of a team: the order's chosen person when they belong to that team, else everyone in it. The
worklist lists every step of the team for its members, and all of them for administrators; the bell rings for the
step's people, and for the administrators once it is overdue (``for_the_bell``).

A transfer of an order's embryo serves the order's line and its client (``follow_embryo``), and a recipient whose
recorded breed is not the one the order asks for is refused (``check_recipient_breed``): the transfer form shows only
the recipients of that breed (the owner's option A).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.client import Client
from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.embryo_bank import EmbryoThaw
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.recipient import Recipient
from app.models.user import User

ADMINISTRATORS = ("admin", "organization_admin")
LABORATORY = ("embryologist",)
VETERINARIANS = ("veterinarian", "et team")
TEAMS = {"Laboratory": LABORATORY, "Veterinarians": VETERINARIANS}
OPEN = ("New", "In progress")

# Proposed (DEC-174), until the vet team confirms them.
IVF_OVERDUE_AFTER = 1  # days after the OPU
EMBRYOS_DUE = 7  # days after the IVF
EMBRYOS_OVERDUE_AFTER = 9
TRANSFER_DUE = 7  # days after the IVF, for a fresh embryo
TRANSFER_OVERDUE_AFTER = 1  # days after its due day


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
    """Every next step of the open orders, worked out from the records."""
    orders = _open_orders(db, org)
    if not orders:
        return []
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
    for s in sessions:
        if s.opu_id in with_batch:
            continue
        out.append(_row(orders, lines[s.order_line_id], "ivf", f"ivf:{s.opu_id}", "IVM and IVF to record",
                        f"OPU of {day(s.opu_date)}, {s.donor_label or 'donor not recorded'}: no IVF batch yet.",
                        "Laboratory", s.opu_date, _state(today, s.opu_date, IVF_OVERDUE_AFTER), f"/opu/{s.opu_id}"))

    # Embryos: an IVF batch of the order with no embryo recorded.
    batches = (db.query(IVFBatch).filter(IVFBatch.organization_id == org,
                                         IVFBatch.order_line_id.in_(list(lines))).all())
    with_embryos = {b for (b,) in db.query(Embryo.ivf_batch_id).filter(
        Embryo.organization_id == org, Embryo.ivf_batch_id.in_([b.ivf_batch_id for b in batches] or [0]))}
    for b in batches:
        if b.ivf_batch_id in with_embryos:
            continue
        due_on = b.ivf_date + timedelta(days=EMBRYOS_DUE) if b.ivf_date else None
        when = f"IVF of {day(b.ivf_date)}" if b.ivf_date else "IVF (date not recorded)"
        out.append(_row(orders, lines[b.order_line_id], "embryos", f"embryos:{b.ivf_batch_id}", "Embryos to record",
                        f"{when}, batch {b.ivf_batch_id}: no embryo recorded yet (day {EMBRYOS_DUE}).", "Laboratory",
                        due_on, _state(today, due_on, EMBRYOS_OVERDUE_AFTER - EMBRYOS_DUE),
                        f"/lab/batches/{b.ivf_batch_id}"))

    # Transfer: embryos of the order ready to go to a recipient.
    ready = (db.query(Embryo).filter(Embryo.organization_id == org, Embryo.order_line_id.in_(list(lines)),
                                     Embryo.status.in_(("Transferable", "Thawed")))
             .order_by(Embryo.embryo_id).all())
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
                        f"{n} embryo{'s' if n != 1 else ''} ready ({', '.join(f'#{e.embryo_id}' for e in embryos[:4])}"
                        f"{' and more' if n > 4 else ''}).", "Veterinarians", due_on,
                        _state(today, due_on, TRANSFER_OVERDUE_AFTER), f"/transfers/new?embryo={embryos[0].embryo_id}",
                        count=n))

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


def _row(orders, line, step, key, title, detail, team, due_on, state, link, count=None) -> dict:
    order = orders[line.order_id]
    return {"key": key, "order_id": order.order_id, "code": order.code, "client_id": order.client_id,
            "line_id": line.line_id, "step": step, "title": title, "detail": detail, "team": team,
            "due_on": due_on, "state": state, "link": link, "count": count,
            "assigned_to_id": order.assigned_to_id}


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
    if recipient is None or not recipient.breed:
        return
    if recipient.breed.strip().casefold() != order.recipient_breed.strip().casefold():
        raise HTTPException(422, f"Order {order.code or order.order_id} asks for {order.recipient_breed} recipients; "
                                 f"recipient {recipient.tag_id} is {recipient.breed}")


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

