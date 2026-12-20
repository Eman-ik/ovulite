"""What each order waits for now, for the orders list (DEC-203): one line per order, worked out from the records.

Nothing is decided here. The steps are the ones the bell and the worklist show: the first work (``order_start.due``), the
hand-offs and the follow-up (``order_handoffs.steps``), the transfers' checks (``worklist.transfer_checks``) and the
inseminations' (``insemination_checks.check_state``). The latest of them comes first: overdue, then due, then to come; the
others are counted. An order with none of these whose pregnancies are not all known says which check it waits for.

``days_late`` is the days past the step's day, or past the end of a check's window; null for a step that is not overdue.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

from sqlalchemy.orm import Session, selectinload

from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.insemination import InseminationCycle
from app.models.user import User
from app.services import order_handoffs, order_start, worklist
from app.services.insemination_checks import CHECK_DUE_DAYS, CHECK_OVERDUE_DAYS, RECHECK_OVERDUE_DAYS, check_state, sorted_checks

OPEN = ("New", "In progress")
_RANK = {"overdue": 0, "due": 1, "to schedule": 2, "upcoming": 3}
_CHECK = {"first": "First check (PC1) to record", "recheck": "Recheck to record", "second": "Second check (PC2) to record"}


def _step(title: str, who: str, state: str, due_on: Optional[date], late: Optional[int] = None) -> dict:
    return {"title": title, "who": who, "state": state, "due_on": due_on, "days_late": late if state == "overdue" else None}


def of_orders(db: Session, org: int, today: date, orders: list[ClientOrder], progress: dict[int, dict], user: User) -> dict[int, dict]:
    """Each order's next step by its id; an order that waits for nothing is not in the answer."""
    ids = {o.order_id for o in orders}
    if not ids:
        return {}
    found: dict[int, list[dict]] = defaultdict(list)
    for r in order_start.due(db, org, today, user):
        if r["order_id"] in ids:
            title = f"OPU to start: donor {r['donors'][0]}" if r["kind"] == "OPU" and r["donors"] else f"{r['kind']} to start"
            state = "due" if r["state"] == "today" else r["state"]
            found[r["order_id"]].append(_step(title, r["assigned_to_name"] or "Veterinarians", state, r["planned_on"], -r["days_from_today"]))
    for r in order_handoffs.steps(db, org, today):
        if r["order_id"] in ids:
            late = (today - r["due_on"]).days if r["due_on"] else None
            found[r["order_id"]].append(_step(r["title"], r["assigned_to_name"] or r["team"], r["state"], r["due_on"], late))
    still_open = {o.order_id for o in orders if o.status in OPEN}
    for c in worklist.transfer_checks(db, org, today):
        if c["order_id"] in still_open:
            found[c["order_id"]].append(_transfer_check(c, today))
    for order_id, step in _insemination_checks(db, org, today, still_open):
        found[order_id].append(step)
    new = {o.order_id for o in orders if o.status == "New"}
    for order_id in still_open - set(found):
        waiting = (_step("Order to start", "Administrators", "upcoming", None) if order_id in new  # from the next day a step of its own
                   else _awaited(progress[order_id]))
        if waiting:
            found[order_id].append(waiting)
    out = {}
    for order_id, rows in found.items():
        rows.sort(key=lambda s: (_RANK.get(s["state"], 3), s["due_on"] or date.max))
        out[order_id] = {**rows[0], "others": len(rows) - 1}
    return out


def _transfer_check(c: dict, today: date) -> dict:
    """A transfer's check as the worklist lists it: the first is late once its window ends, a recheck after 21 days."""
    if c["kind"] == "recheck":
        since = c["last_check_date"]
        return _step(_CHECK["recheck"], "Veterinarians", c["state"], since, (today - since).days - worklist.RECHECK_OVERDUE if since else None)
    if c["kind"] == "second":
        return _step(_CHECK["second"], "Veterinarians", "to schedule", None)
    return _step(_CHECK["first"], "Veterinarians", c["state"], c["et_date"] + timedelta(days=worklist.FIRST_CHECK_FROM),
                 c["days_since_transfer"] - worklist.FIRST_CHECK_UNTIL)


def _insemination_checks(db: Session, org: int, today: date, order_ids: set[int]) -> list[tuple[int, dict]]:
    """The inseminations of these orders whose check is due."""
    rows = (db.query(InseminationCycle, ClientOrderLine.order_id).options(selectinload(InseminationCycle.checks))
            .join(ClientOrderLine, ClientOrderLine.line_id == InseminationCycle.order_line_id)
            .filter(InseminationCycle.organization_id == org, ClientOrderLine.organization_id == org,
                    ClientOrderLine.order_id.in_(order_ids or {0})))
    out = []
    for cycle, order_id in rows:
        status, days, due, overdue = check_state(cycle, today)
        if not due:
            continue
        state = "overdue" if overdue else "due"
        if status == "Recheck":
            since = sorted_checks(cycle)[-1].check_date
            out.append((order_id, _step(_CHECK["recheck"], "Veterinarians", state, since,
                                        (today - since).days - RECHECK_OVERDUE_DAYS if since else None)))
        else:
            out.append((order_id, _step("Insemination's check to record", "Veterinarians", state,
                                        cycle.insemination_date + timedelta(days=CHECK_DUE_DAYS), days - CHECK_OVERDUE_DAYS)))
    return out


def _awaited(progress: dict) -> Optional[dict]:
    """The check an order waits for when nothing is due yet: the soonest first check, or the second."""
    first = []
    for record in (r for line in progress["lines"] for r in line["records"]):
        if record["state"] == "awaiting" and not record["ever_pregnant"]:
            opens = worklist.FIRST_CHECK_FROM if record["kind"] == "transfer" else CHECK_DUE_DAYS
            first.append(date.fromisoformat(record["date"]) + timedelta(days=opens) if record["date"] else None)
    if first:
        return _step("First check (PC1) to come", "Veterinarians", "upcoming", min((d for d in first if d), default=None))
    if progress["awaiting_confirmation"]:
        return _step(_CHECK["second"], "Veterinarians", "to schedule", None)
    return None
