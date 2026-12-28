"""Starting an order and its first work on the worklist (owner, 10 December 2026; migration 062, DEC-173).

An administrator starts a New order (``POST /orders/{id}/start``) with the day its first work is planned and, if
chosen, the member of staff it is for. The first work is the OPU for an order whose lines are for embryo transfer (or
say nothing), the insemination for an order whose lines are all for insemination. The order is In progress from then
on; a New order is no one else's work yet (the administrator may still be settling its terms). Status no longer moves
from New to In progress by hand; a record linked to the order's lines still starts it (``order_spine``).

The worklist lists every started order whose first work no record serves yet, computed from the records: for an OPU,
each donor's line until an OPU session (a pooled one counts for each of its donors), IVF batch or transfer serves it
(DEC-180; an order whose lines name no donor, until any record serves it); for an insemination, an insemination serving
one of its lines. It is overdue after its planned day. Veterinarians, embryologists and administrators see the same list; the one it is for
sees it marked as theirs.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.client import Client
from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.donor import Donor
from app.models.et_transfer import ETTransfer
from app.models.insemination import InseminationCycle
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.opu_session_donor import OPUSessionDonor
from app.models.user import User
from app.services import opu_lines

WORK_ROLES = ("admin", "organization_admin", "veterinarian", "embryologist", "et team")
# Whom an order's first work (the OPU, or an insemination) may be planned for: it is done at the farm, by the
# veterinarian (owner, 10 December 2026, DEC-178), or by an administrator.
ASSIGNABLE_ROLES = ("admin", "organization_admin", "veterinarian", "et team")
DAYS_AHEAD = 366  # a first work planned more than a year ahead is a typing mistake


def kind_of(lines: list[ClientOrderLine]) -> str:
    return "Insemination" if lines and all(line.purpose == "Insemination" for line in lines) else "OPU"


def check_plan(db: Session, order: ClientOrder, planned_on: Optional[date], assigned_to_id: Optional[int]) -> None:
    if planned_on is not None:
        if planned_on.year < 2000:
            raise HTTPException(422, "The planned day is before 2000")
        if order.order_date is not None and planned_on < order.order_date:
            raise HTTPException(422, f"The planned day ({planned_on.isoformat()}) is before the order's date "
                                f"({order.order_date.isoformat()})")
        if planned_on > date.today() + timedelta(days=DAYS_AHEAD):
            raise HTTPException(422, "The planned day is more than a year ahead")
    if assigned_to_id is not None:
        person = db.query(User).filter(User.user_id == assigned_to_id,
                                       User.organization_id == order.organization_id).first()
        if person is None or not person.active or person.role not in ASSIGNABLE_ROLES:
            raise HTTPException(422, "assigned_to_id does not name an active veterinarian or administrator of your "
                                     "organization")


def start(db: Session, order: ClientOrder, planned_on: date, assigned_to_id: Optional[int], user: User) -> None:
    if order.status != "New":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Only a New order is started; this one is {order.status}")
    if not order.lines:  # DEC-182: the first work serves a line; a new order has one (set_up), an older one may not
        raise HTTPException(422, "This order has no line, so its first work would serve nothing: add its first line "
                                 "(what it is for); adding it starts the order")
    check_plan(db, order, planned_on, assigned_to_id)
    order.planned_start_on = planned_on
    order.assigned_to_id = assigned_to_id
    order.status = "In progress"
    order.started_at = datetime.now(timezone.utc).replace(tzinfo=None)
    order.started_by_id = user.user_id


def _served_lines(db: Session, org: int, line_ids: list[int], kind: str) -> set[int]:
    if not line_ids:
        return set()
    models = (InseminationCycle,) if kind == "Insemination" else (OPUSession, IVFBatch, ETTransfer)
    served: set[int] = set()
    for model in models:
        served |= {line for (line,) in db.query(model.order_line_id).filter(
            model.organization_id == org, model.order_line_id.in_(line_ids)).distinct()}
    if kind != "Insemination":  # DEC-206: a pooled session's donor collected for this line serves it too
        served |= {line for (line,) in db.query(OPUSessionDonor.order_line_id).filter(
            OPUSessionDonor.organization_id == org, OPUSessionDonor.order_line_id.in_(line_ids)).distinct()}
    return served


def _donors_collected(db: Session, org: int, line_ids: list[int]) -> set[int]:
    """The donors of the OPU sessions serving the order: a pooled session serves each of its donors' lines."""
    sessions = [s for (s,) in db.query(OPUSession.opu_id).filter(OPUSession.organization_id == org,
                                                                 opu_lines.serving(line_ids))]
    if not sessions:
        return set()
    return {d for (d,) in db.query(OPUSessionDonor.donor_id).filter(OPUSessionDonor.opu_id.in_(sessions))}


def unstarted(db: Session, org: int, lines: list[ClientOrderLine]) -> list[ClientOrderLine]:
    """The order's lines whose first work no record serves yet (DEC-180).

    Each donor's line is its own first work: its OPU is asked for until an OPU session (a pooled one counts for each
    of its donors), IVF batch or transfer serves that line. An order whose lines name no donor (one per sire, or one)
    asks for one OPU until any record serves it; an insemination order for one insemination."""
    lines = sorted(lines, key=lambda x: x.line_id)
    kind = kind_of(lines)
    if kind == "Insemination":
        return [] if _served_lines(db, org, [x.line_id for x in lines], kind) else lines[:1]
    work = [x for x in lines if x.purpose != "Insemination"] or lines
    ids = [x.line_id for x in work]
    served = _served_lines(db, org, ids, kind)
    with_donor = [x for x in work if x.donor_id]
    if not with_donor:
        return [] if served else work[:1]
    collected = _donors_collected(db, org, ids)
    return [x for x in with_donor if x.line_id not in served and x.donor_id not in collected]


def due(db: Session, org: int, today: date, user: User) -> list[dict]:
    """The started orders' first work no record serves yet, one row per donor line (DEC-180), soonest first."""
    orders = (db.query(ClientOrder).filter(ClientOrder.organization_id == org, ClientOrder.status == "In progress",
                                           ClientOrder.planned_start_on.isnot(None))
              .order_by(ClientOrder.planned_start_on, ClientOrder.order_id).all())
    out = []
    for order in orders:
        lines = (db.query(ClientOrderLine).filter(ClientOrderLine.order_id == order.order_id,
                                                  ClientOrderLine.organization_id == org).all())
        kind = kind_of(lines)
        todo = unstarted(db, org, lines)
        if not todo:
            continue
        person = db.get(User, order.assigned_to_id) if order.assigned_to_id else None
        if person is not None and (not person.active or person.role not in ASSIGNABLE_ROLES):
            person = None  # DEC-202: the account was closed, or no longer does this work: it is the team's again
        days = (order.planned_start_on - today).days
        client_name = db.query(Client.name).filter(Client.client_id == order.client_id).scalar()
        # An insemination order names every donor on its one row; an OPU row names its own line's donor.
        donor_lines = lines if kind == "Insemination" else todo
        for line in todo:
            ids = [x.donor_id for x in (donor_lines if kind == "Insemination" else [line]) if x.donor_id]
            donors = [tag for (tag,) in db.query(Donor.tag_id).filter(Donor.donor_id.in_(ids),
                                                                      Donor.organization_id == org)] if ids else []
            farm = (db.query(Donor.farm_location).filter(Donor.donor_id.in_(ids), Donor.organization_id == org)
                    .first() or (None,))[0] if ids else None
            # The work opens on its own form, filled from the order (DEC-178): the OPU's form with the line, its donor
            # and the planned day.
            # DEC-181: an insemination opens the insemination form, filled from the order's line and day.
            day = min(order.planned_start_on, today).isoformat()
            link = (f"/opu/new?line={line.line_id}&day={day}" if kind == "OPU"
                    else f"/insemination?new=1&order={order.order_id}&line={line.line_id}&day={day}")
            out.append({
                "order_id": order.order_id, "code": order.code,
                "client_id": order.client_id, "client_name": client_name,
                "kind": kind, "planned_on": order.planned_start_on, "days_from_today": days,
                "state": "overdue" if days < 0 else "today" if days == 0 else "upcoming",
                "assigned_to_id": person.user_id if person else None,
                "assigned_to_name": (person.full_name or person.username) if person else None,
                "assigned_to_me": person is not None and person.user_id == user.user_id,
                "donors": sorted(donors), "farm": farm, "pregnancies_ordered": order.pregnancies_ordered,
                "line_id": line.line_id, "link": link,
            })
    return out


ADMINISTRATORS = ("admin", "organization_admin")


def for_the_bell(db: Session, org: int, today: date, user: User) -> list[dict]:
    """The orders to start that ring this person's bell (owner, 10 December 2026).

    An order chosen for someone rings only their bell; one for anyone on the team rings everyone's who does the work.
    Once its planned day has passed with no record serving it, the administrators' bells ring too, so it is taken up.
    The worklist still lists every order to start for the whole team.
    """
    if user.role not in WORK_ROLES:
        return []
    admin = user.role in ADMINISTRATORS
    out = []
    for row in due(db, org, today, user):
        if row["kind"] == "OPU" and user.role not in ASSIGNABLE_ROLES:
            continue  # the OPU is the veterinarian's (DEC-178): the laboratory's bell waits for its session
        if row["assigned_to_id"] is None:
            why = "for anyone on the team"
        elif row["assigned_to_me"]:
            why = "for you"
        elif admin and row["state"] == "overdue":
            why = f"for {row['assigned_to_name']}, overdue"
        else:
            continue
        out.append({**row, "why": why})
    return out
