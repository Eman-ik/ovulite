"""Pregnancy checks due, for the bell (DEC-170; SRS FR4.12, FR4.21, FR4.37).

When a first pregnancy check (PC1), a recheck or a second check (PC2) is due, the people who record it are told in the
bell: veterinarians and administrators (the owner, 8 December; not the embryologist since 20 December, DEC-197, who cannot
record one). What is due is the worklist's own
decision (``app/services/worklist.py``, Appendix F's windows); this only groups it, so the bell, the worklist and the home
pages never disagree. Each group lists the transfers it counts, so the bell can tell a new one from one already cleared.

The owner, 10 December (DEC-173): a started client order rings the bell of the person it is for (everyone's who does
the work when it is for anyone on the team), and the administrators' too once its planned day has passed
(``order_start.for_the_bell()``). After its first work, each next step rings the bell of the team, or the chosen
person, that does it (``order_handoffs.for_the_bell()``, DEC-174).

The owner, 20 December (DEC-197): nobody is told of work they cannot do, and an administrator is told only through the
client's order: what waits for them on it, what is overdue on it, and its overdue pregnancy checks.

The review's item 15 (DEC-190): what each person cleared or marked seen is kept here (``GET`` and ``PUT /seen``), so it
follows them to another computer.
"""
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, ET_WRITE_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.bell_mark import BellMark
from app.models.client import Client
from app.models.client_order import ClientOrder
from app.models.user import User
from app.services import field_rules, order_handoffs, order_start, role_home, worklist

router = APIRouter()
# What a person cleared from the bell (DEC-190) is their own, not a record: every staff role's bell keeps it, the
# researcher's too (their bell shows the dashboard's alerts), so it is mounted apart from the records' guard.
seen_router = APIRouter()

WORKLIST_PAGE = "/activity"


class CheckAlert(BaseModel):
    key: str
    kind: Literal["first", "recheck", "second", "plan"]
    state: Literal["overdue", "due", "to schedule"]
    severity: Literal["critical", "warning", "info"]
    title: str
    detail: str
    count: int
    # The transfers counted, by their database key (the bell keeps the ones cleared) and by ET number (shown). For a
    # "plan" group (DEC-186): the planned transfers' keys, named by ``labels``.
    transfer_ids: list[int]
    et_numbers: list[int | None]
    labels: list[str] = []
    orders: list[str] = []  # the client orders these checks serve (DEC-175), by code
    link: str


class CheckAlerts(BaseModel):
    as_of: date
    alerts: list[CheckAlert]


def _groups() -> tuple[tuple[str, str, str, str, str, str], ...]:
    """(key, kind, state, severity, title, detail), the most pressing first. The windows are the worklist's."""
    return (
        ("pc1_overdue", "first", "overdue", "critical", "First pregnancy check (PC1) overdue",
         f"No result more than {worklist.FIRST_CHECK_UNTIL} days after the transfer."),
        ("recheck_overdue", "recheck", "overdue", "critical", "Recheck overdue",
         f"A recheck still unresolved more than {worklist.RECHECK_OVERDUE} days later."),
        ("pc1_due", "first", "due", "warning", "First pregnancy check (PC1) due",
         f"{worklist.FIRST_CHECK_FROM} to {worklist.FIRST_CHECK_UNTIL} days after the transfer, no result yet."),
        ("recheck_due", "recheck", "due", "warning", "Recheck due", "A recheck was recorded and is not resolved yet."),
        ("pc2_to_schedule", "second", "to schedule", "info", "Second pregnancy check (PC2) to schedule",
         "Pregnant at the first check, and no later check recorded."),
    )


@router.get("/checks", response_model=CheckAlerts)
def checks_due(db: Session = Depends(get_db),
               current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> CheckAlerts:
    """Pregnancy checks due today, grouped for the bell. A group with nothing in it is left out."""
    today = date.today()
    rows = worklist.transfer_checks(db, current_user.organization_id, today)
    alerts = []
    for key, kind, state, severity, title, detail in _groups():
        counted = [r for r in rows if r["kind"] == kind and r["state"] == state]
        if counted:
            alerts.append(CheckAlert(key=key, kind=kind, state=state, severity=severity, title=title, detail=detail,
                                     count=len(counted), transfer_ids=[r["transfer_id"] for r in counted],
                                     et_numbers=[r["et_number"] for r in counted],
                                     orders=sorted({r["order_code"] or f"Order {r['order_id']}" for r in counted
                                                    if r["order_id"] is not None}),
                                     link=WORKLIST_PAGE))
    # DEC-186: a planned transfer whose recipient was sold, died, was culled or deactivated, at once.
    gone = field_rules.plans_with_recipient_gone(db, current_user.organization_id)
    if gone:
        alerts.insert(0, CheckAlert(
            key="plan_recipient_gone", kind="plan", state="overdue", severity="critical",
            title="Planned transfer: the recipient is no longer available",
            detail="Recorded sold, dead, culled or deactivated by the plan's day: cancel the plan (the embryo's "
                   "fate) and plan another recipient.",
            count=len(gone), transfer_ids=[p.planned_id for p, _ in gone], et_numbers=[None] * len(gone),
            labels=[f"{p.recipient.tag_id if p.recipient else 'recipient'}, plan of {p.planned_date.isoformat()}"
                    for p, _ in gone],
            link=WORKLIST_PAGE))
    return CheckAlerts(as_of=today, alerts=alerts)


class OrderAlert(BaseModel):
    key: str  # "start:<order>", "ivf:<opu>", "embryos:<batch>", "transfer:<line>", "check:<order>"
    order_id: int
    code: str | None
    client_id: int | None = None
    client_name: str | None
    title: str
    detail: str
    due_on: date | None
    state: Literal["overdue", "today", "due", "upcoming"]
    why: str
    link: str


class LateMessages(BaseModel):
    """DEC-202: visitors' messages waiting too long for an answer or a decision, for the administrators."""
    count: int
    days: int  # the longest wait


class OrderAlerts(BaseModel):
    as_of: date
    alerts: list[OrderAlert]
    late_messages: LateMessages | None = None


def _last_day(row: dict) -> date:
    """The last day an overdue check was still on time, by the worklist's windows."""
    if row["kind"] == "recheck":
        return row["last_check_date"] + timedelta(days=worklist.RECHECK_OVERDUE)
    return row["et_date"] + timedelta(days=worklist.FIRST_CHECK_UNTIL)


def _overdue_checks(db: Session, org: int, today: date) -> list[OrderAlert]:
    """An open order's overdue pregnancy checks, as one item of the order: how an administrator hears of them (DEC-197)."""
    late: dict[int, list[dict]] = {}
    for row in worklist.transfer_checks(db, org, today):
        if row["order_id"] is not None and row["state"] == "overdue":
            late.setdefault(row["order_id"], []).append(row)
    if not late:
        return []
    orders = (db.query(ClientOrder, Client.name).outerjoin(Client, Client.client_id == ClientOrder.client_id)
              .filter(ClientOrder.organization_id == org, ClientOrder.order_id.in_(late),
                      ClientOrder.status.in_(order_handoffs.OPEN)).all())
    return [OrderAlert(key=f"check:{order.order_id}", order_id=order.order_id, code=order.code, client_id=order.client_id,
                       client_name=name, title="Pregnancy check overdue",
                       detail=", ".join(f"ET {r['et_number']}" for r in late[order.order_id]) + ".",
                       due_on=min(_last_day(r) for r in late[order.order_id]),  # the longest late (DEC-200)
                       state="overdue", why="for the veterinarians, overdue", link=f"/orders/{order.order_id}")
            for order, name in orders]


@router.get("/orders", response_model=OrderAlerts)
def order_alerts(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> OrderAlerts:
    """The client orders' work that rings this person's bell: an order to start (DEC-173) and the next step after its
    first work, IVF, embryos or transfer (DEC-174). Overdue first, then by day."""
    today = date.today()
    org = current_user.organization_id
    # One alert per donor line (DEC-180): each donor's OPU is its own first work.
    alerts = [OrderAlert(key=f"start:{r['order_id']}:{r['line_id']}", order_id=r["order_id"], code=r["code"],
                         client_id=r["client_id"], client_name=r["client_name"], title=f"{r['kind']} to start",
                         detail=(f"The order's first work, donor {r['donors'][0]}." if r["kind"] == "OPU" and r["donors"]
                                 else "The order's first work" + (f", donors {', '.join(r['donors'])}." if r["donors"]
                                                                  else ".")),
                         due_on=r["planned_on"],
                         state=r["state"], why=r["why"], link=r["link"])
              for r in order_start.for_the_bell(db, org, today, current_user)]
    alerts += [OrderAlert(key=r["key"], order_id=r["order_id"], code=r["code"], client_id=r["client_id"],
                          client_name=r["client_name"], title=r["title"], detail=r["detail"], due_on=r["due_on"], state=r["state"], why=r["why"],
                          link=r["link"])
               for r in order_handoffs.for_the_bell(db, org, today, current_user)]
    late = None
    if current_user.role in ADMIN_ROLES:
        alerts += _overdue_checks(db, org, today)
        count, days = role_home.late_leads(db, org, today)
        late = LateMessages(count=count, days=days) if count else None
    alerts.sort(key=lambda a: (a.state != "overdue", a.due_on or today, a.order_id))
    return OrderAlerts(as_of=today, alerts=alerts, late_messages=late)


# ── What the person cleared or marked seen (the review's item 15, DEC-190) ────────────────────────────────────────────

Key = Annotated[str, Field(max_length=600)]  # an alert's, a check's or an order step's key, as the bell makes it
Keys = Annotated[list[Key], Field(max_length=3000)]


class BellMarks(BaseModel):
    """The bell's cleared keys and counts, as the browser keeps them (``ClearedBell`` in ``Topbar.tsx``)."""
    model_config = ConfigDict(extra="forbid")

    alerts: Keys = []
    waiting: Annotated[dict[Annotated[str, Field(max_length=50)], Annotated[int, Field(ge=0, le=1_000_000)]],
                       Field(max_length=50)] = {}
    checks: Keys = []
    orders: Keys = []


@seen_router.get("/seen", response_model=BellMarks)
def seen(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> BellMarks:
    row = db.get(BellMark, current_user.user_id)
    if row is None or row.organization_id != current_user.organization_id:
        return BellMarks()
    try:
        return BellMarks.model_validate(row.marks)
    except ValueError:
        return BellMarks()  # unreadable: nothing cleared, rather than an error on every page


@seen_router.put("/seen", response_model=BellMarks)
def keep_seen(marks: BellMarks, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> BellMarks:
    row = db.get(BellMark, current_user.user_id)
    if row is None:
        row = BellMark(user_id=current_user.user_id, organization_id=current_user.organization_id, marks={})
        db.add(row)
    row.organization_id = current_user.organization_id
    row.marks = marks.model_dump()
    db.commit()
    return marks
