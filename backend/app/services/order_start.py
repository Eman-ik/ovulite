"""Starting an order and its first work on the worklist (owner, 10 December 2026; migration 062, DEC-173).

An administrator starts a New order (``POST /orders/{id}/start``) with the day its first work is planned and, if
chosen, the member of staff it is for. The first work is the OPU for an order whose lines are for embryo transfer (or
say nothing), the insemination for an order whose lines are all for insemination. The order is In progress from then
on; a New order is no one else's work yet (the administrator may still be settling its terms). Status no longer moves
from New to In progress by hand; a record linked to the order's lines still starts it (``order_spine``).

The worklist lists every started order whose first work no record serves yet, computed from the records: for an OPU,
an OPU session, IVF batch or transfer serving one of its lines; for an insemination, an insemination serving one. It is
overdue after its planned day. Veterinarians, embryologists and administrators see the same list; the one it is for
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
from app.models.user import User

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
    return served


def due(db: Session, org: int, today: date, user: User) -> list[dict]:
    """The started orders whose first work no record serves yet, soonest first."""
    orders = (db.query(ClientOrder).filter(ClientOrder.organization_id == org, ClientOrder.status == "In progress",
                                           ClientOrder.planned_start_on.isnot(None))
              .order_by(ClientOrder.planned_start_on, ClientOrder.order_id).all())
    out = []
    for order in orders:
        lines = (db.query(ClientOrderLine).filter(ClientOrderLine.order_id == order.order_id,
                                                  ClientOrderLine.organization_id == org).all())
        kind = kind_of(lines)
        if _served_lines(db, org, [line.line_id for line in lines], kind):
            continue
        donors = [tag for (tag,) in db.query(Donor.tag_id).filter(
            Donor.donor_id.in_([line.donor_id for line in lines if line.donor_id]), Donor.organization_id == org)]
        farm = (db.query(Donor.farm_location).filter(Donor.donor_id.in_([line.donor_id for line in lines if line.donor_id]),
                                                     Donor.organization_id == org).first() or (None,))[0]
        person = db.get(User, order.assigned_to_id) if order.assigned_to_id else None
        days = (order.planned_start_on - today).days
        # The work opens on its own form, filled from the order (owner, 10 December 2026, DEC-178): the OPU's form with
        # the line, its donor and the planned day; an insemination from the order's page.
        first_line = next((line for line in sorted(lines, key=lambda x: x.line_id)), None)
        link = (f"/opu/new?line={first_line.line_id}&day={min(order.planned_start_on, today).isoformat()}"
                if kind == "OPU" and first_line is not None else f"/orders/{order.order_id}")
        out.append({
            "order_id": order.order_id, "code": order.code,
            "client_name": db.query(Client.name).filter(Client.client_id == order.client_id).scalar(),
            "kind": kind, "planned_on": order.planned_start_on, "days_from_today": days,
            "state": "overdue" if days < 0 else "today" if days == 0 else "upcoming",
            "assigned_to_id": order.assigned_to_id,
            "assigned_to_name": (person.full_name or person.username) if person else None,
            "assigned_to_me": order.assigned_to_id == user.user_id,
            "donors": sorted(donors), "farm": farm, "pregnancies_ordered": order.pregnancies_ordered,
            "line_id": first_line.line_id if first_line else None, "link": link,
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
