"""Each role's home (SRS FR7.11, FRONTEND_SPEC §3; DEC-107 step 12): the few things that role looks at first.

Computed here, once, from the records and with the rules the rest of the server already uses (the worklist, the QC
alerts' states, the embryo bank, order progress), so the home never says something another page contradicts:

* **Administrator: the programme today.** Sign-ups waiting for approval, review flags open, lab QC alerts open,
  pregnancy checks overdue, transfers recorded this week, planned transfers listed for action, open orders.
* **Embryologist: today in the laboratory.** OPU sessions recorded today, IVF batches in culture by day, embryos in
  culture with no grade, Transferable embryos, the frozen bank's places and storage ending, lab QC alerts open.
* **Veterinarian: today in the field.** Transfers planned for today, pregnancy checks overdue and due, transfer days,
  recipients in synchronization and their steps due, inseminations awaiting a check.
* **Researcher: the programme's results.** The pregnancy rate at the first check with its counts and 95% interval,
  transfers awaiting a result, lost to follow-up, the blastocyst rate with its counts.

A figure that cannot be computed is returned with ``value`` None and says why; it is never shown as zero. Orders have
no due date, so none is called "behind schedule": the home says how many are open, and how many have no definition of
a delivered pregnancy (DEC-108).
"""
from __future__ import annotations

import logging
import math
from datetime import date, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.auth.dependencies import canonical_role
from app.models.client_order import ClientOrder
from app.models.embryo import Embryo
from app.models.embryo_bank import StorageLocation
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.organization import OrganizationMembership
from app.models.planned_transfer import PlannedTransfer
from app.models.review_flag import ReviewFlag
from app.models.synchronization_enrollment import SynchronizationEnrollment
from app.models.user import User
from app.services import field_rules, worklist
from app.services.pregnancy_results import normalize_pregnancy_result

logger = logging.getLogger(__name__)

STORAGE_REMINDER_DAYS = 60  # SRS FR3.21, Appendix F: the bank page's "storage ends within 60 days"
CULTURE_DAYS = 7  # an IVF batch is in culture until its blastocysts are counted, at most a week (as the lab board)

TITLES = {
    "admin": ("The programme today", "What is waiting for an administrator across every team, from the records."),
    "embryologist": ("Today in the laboratory", "Sessions, batches in culture, embryos to grade, freeze or send to "
                                                "transfer, and the frozen bank, from the laboratory's records."),
    "veterinarian": ("Today in the field", "Transfers planned, pregnancy checks due and overdue, and recipients in "
                                           "synchronization, from the records."),
    "researcher": ("The programme's results", "Rates with the counts behind them and their 95% intervals, over every "
                                              "record; the comparisons and trends follow below."),
}


def _item(key: str, label: str, value: Optional[int], link: str, detail: Optional[str] = None,
          attention: bool = False, **rate) -> dict:
    return {"key": key, "label": label, "value": value, "detail": detail, "link": link,
            "tone": "attention" if attention and value else "neutral", **rate}


def _plural(n: int, one: str, many: Optional[str] = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[Optional[float], Optional[float]]:
    if n == 0:
        return None, None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


# ── The parts several roles share ─────────────────────────────────────────────────────────────────────────────────

def quality_open(db: Session, user: User) -> dict:
    """Open lab QC alerts, as the QC page counts them (computed on the records; acted-on ones kept, migration 031)."""
    from app.services import qc_alerts
    try:
        alerts = qc_alerts.visible(qc_alerts.with_states(db, user.organization_id,
                                                         qc_alerts.current_alerts(db, user.organization_id)), user)
        stopped = qc_alerts.stopped_reason(db, user.organization_id)
    except Exception:  # QC answers 503 on its own page; here the figure is simply not available
        logger.exception("QC alerts could not be computed for the home page")
        return _item("qc_alerts_open", "Lab QC alerts open", None, "/quality",
                     "Quality control could not be computed just now; the QC page says why")
    open_ = sum(1 for a in alerts if a.get("status") == qc_alerts.OPEN)
    acknowledged = sum(1 for a in alerts if a.get("status") == qc_alerts.ACKNOWLEDGED)
    if stopped:  # SRS FR8.8 (Phase 7f): nothing was assessed, so there is no figure; 0 would read as "no alert"
        return _item("qc_alerts_open", "Lab QC alerts open", None, "/quality", stopped)
    return _item("qc_alerts_open", "Lab QC alerts open", open_, "/quality",
                 f"{acknowledged} acknowledged, not yet resolved" if acknowledged else "None acknowledged and waiting",
                 attention=True)


def _checks(db: Session, org_id: int, today: date) -> dict[str, int]:
    rows = worklist.transfer_checks(db, org_id, today)
    return {
        "overdue": sum(1 for r in rows if r["state"] == "overdue"),
        "due": sum(1 for r in rows if r["state"] == "due"),
        "second": sum(1 for r in rows if r["state"] == "to schedule"),
        "rechecks": sum(1 for r in rows if r["kind"] == "recheck"),
    }


def _plans(db: Session, org_id: int, today: date) -> dict[str, int]:
    open_plans = db.query(PlannedTransfer).filter(PlannedTransfer.organization_id == org_id,
                                                  PlannedTransfer.status == "Planned").all()
    states = [field_rules.plan_state(p, today) for p in open_plans]
    return {"today": states.count("today"), "stale": states.count("stale"), "past": states.count("past"),
            "upcoming": states.count("upcoming"), "open": len(open_plans)}


# ── Each role ─────────────────────────────────────────────────────────────────────────────────────────────────────

def waiting_for_admin(db: Session, org_id: int) -> dict[str, int]:
    """What waits for an administrator: sign-ups to approve, and visitors' new leads, not contacted yet (SRS FR1.25, CI-9;
    DEC-183). The
    home page and the bell read it here. Consultation requests are not counted since DEC-171: no screen answers them."""
    from app.models.public_inquiry import PublicInquiry

    asked = db.query(func.count(PublicInquiry.inquiry_id)).filter(
        PublicInquiry.organization_id == org_id, PublicInquiry.status == "New").scalar() or 0
    return {"sign_ups": db.query(func.count(OrganizationMembership.membership_id)).filter(
                OrganizationMembership.organization_id == org_id, OrganizationMembership.status == "pending").scalar() or 0,
            "messages": asked}


LEAD_NEW_DAYS = 2  # DEC-202, proposed: a message still New after this many days is named again
LEAD_CONTACTED_DAYS = 7  # and one contacted, with no client made nor declined, after this many


def late_leads(db: Session, org_id: int, today: date) -> tuple[int, int]:
    """DEC-202: the visitors' messages waiting too long, and the days the longest of them has waited. Opening Messages
    cleared the bell of them, and nothing named one again."""
    from app.models.public_inquiry import PublicInquiry

    waited = []
    for status, made, set_at in db.query(PublicInquiry.status, PublicInquiry.created_at, PublicInquiry.handled_at).filter(
            PublicInquiry.organization_id == org_id, PublicInquiry.status.in_(("New", "Contacted"))):
        since, limit = (made, LEAD_NEW_DAYS) if status == "New" else (set_at or made, LEAD_CONTACTED_DAYS)
        days = (today - since.date()).days
        if days >= limit:
            waited.append(days)
    return len(waited), max(waited, default=0)


def _admin(db: Session, user: User, today: date) -> list[dict]:
    org_id = user.organization_id
    waits = waiting_for_admin(db, org_id)
    waiting = waits["sign_ups"]
    flags = dict(db.query(ReviewFlag.status, func.count(ReviewFlag.flag_id))
                 .filter(ReviewFlag.organization_id == org_id).group_by(ReviewFlag.status).all())
    checks = _checks(db, org_id, today)
    week_start = today - timedelta(days=6)
    this_week = db.query(func.count(ETTransfer.transfer_id)).filter(
        ETTransfer.organization_id == org_id, ETTransfer.et_date >= week_start, ETTransfer.et_date <= today).scalar() or 0
    plans = _plans(db, org_id, today)
    orders = db.query(ClientOrder).filter(ClientOrder.organization_id == org_id,
                                          ClientOrder.status.in_(("New", "In progress"))).all()
    undefined = sum(1 for o in orders if not o.delivered_basis)
    return [
        _item("messages_waiting", "Messages from visitors", waits["messages"], "/messages",
              "Answer each and mark it contacted" if waits["messages"] else "No message is waiting", attention=True),
        _item("signups_waiting", "Sign-ups waiting for approval", waiting, "/settings/users",
              "Approve or reject each in Users & approvals" if waiting else "Nobody is waiting", attention=True),
        _item("review_flags_open", "Review flags open", flags.get("Open", 0), "/data/review-flags",
              f"{flags.get('Answered', 0)} answered by the vet team, waiting to be closed", attention=False),
        quality_open(db, user),
        _item("checks_overdue", "Pregnancy checks overdue", checks["overdue"], "/activity",
              f"{_plural(checks['due'], 'more check')} due now; {checks['second']} second checks to schedule",
              attention=True),
        _item("transfers_this_week", "Transfers recorded this week", this_week, "/transfers",
              f"{week_start.isoformat()} to {today.isoformat()}"),
        _item("plans_for_action", "Planned transfers listed for action", plans["stale"], "/activity",
              f"More than 2 days past their day; {_plural(plans['open'], 'plan')} open in all", attention=True),
        _item("orders_open", "Client orders open", len(orders), "/orders",
              (f"{undefined} of them record no definition of a delivered pregnancy, so their progress is not counted; "
               "no order records a due date") if undefined else "No order records a due date"),
    ]


def _embryologist(db: Session, user: User, today: date) -> list[dict]:
    org_id = user.organization_id
    sessions_today = db.query(func.count(OPUSession.opu_id)).filter(
        OPUSession.organization_id == org_id, OPUSession.opu_date == today).scalar() or 0
    culture = db.query(IVFBatch.ivf_date).filter(
        IVFBatch.organization_id == org_id, IVFBatch.ivf_date.isnot(None), IVFBatch.blastocysts.is_(None),
        IVFBatch.ivf_date >= today - timedelta(days=CULTURE_DAYS), IVFBatch.ivf_date <= today).all()
    by_day: dict[int, int] = {}
    for (ivf_date,) in culture:
        day = (today - ivf_date).days
        by_day[day] = by_day.get(day, 0) + 1
    in_culture = db.query(Embryo).filter(Embryo.organization_id == org_id, Embryo.status == "In Culture").all()
    to_grade = sum(1 for e in in_culture if e.grade is None)
    transferable = db.query(func.count(Embryo.embryo_id)).filter(
        Embryo.organization_id == org_id, Embryo.status == "Transferable").scalar() or 0
    reserved = db.query(func.count(Embryo.embryo_id)).filter(
        Embryo.organization_id == org_id, Embryo.status == "Assigned").scalar() or 0
    places = db.query(func.count(StorageLocation.location_id)).filter(
        StorageLocation.organization_id == org_id, StorageLocation.active.is_(True)).scalar() or 0
    frozen = db.query(Embryo).filter(Embryo.organization_id == org_id, Embryo.status == "Frozen").all()
    placed = sum(1 for e in frozen if e.storage_location_id is not None)
    ending = [e for e in frozen if e.storage_end_date and (e.storage_end_date - today).days <= STORAGE_REMINDER_DAYS]
    past = sum(1 for e in ending if e.storage_end_date < today)
    return [
        _item("opu_sessions_today", "OPU sessions recorded today", sessions_today, "/opu",
              "Nothing records the sessions planned, so only those recorded are counted"),
        _item("batches_in_culture", "IVF batches in culture", len(culture), "/lab/batches",
              (" · ".join(f"Day {d}: {n}" for d, n in sorted(by_day.items())) + "; blastocysts not counted yet")
              if culture else f"No batch from the last {CULTURE_DAYS} days is waiting for its blastocyst count"),
        _item("embryos_to_grade", "Embryos in culture with no grade", to_grade, "/embryos",
              f"{len(in_culture)} embryos recorded in culture", attention=True),
        _item("embryos_transferable", "Transferable embryos", transferable, "/embryos",
              f"Ready to freeze or send to transfer; {reserved} more reserved for a planned transfer"),
        _item("bank_places", "Free places in the bank", max(places - placed, 0), "/embryos/bank",
              f"{placed} of {places} places hold a frozen embryo; {len(frozen) - placed} frozen embryos have no place "
              "recorded"),
        _item("storage_ending", f"Storage ending within {STORAGE_REMINDER_DAYS} days", len(ending), "/embryos/bank",
              f"{past} already past their storage end" if past else "None past its storage end", attention=True),
        quality_open(db, user),
    ]


def _veterinarian(db: Session, user: User, today: date) -> list[dict]:
    org_id = user.organization_id
    plans = _plans(db, org_id, today)
    checks = _checks(db, org_id, today)
    treatments, transfer_days = worklist.schedules(db, org_id, today)
    active = db.query(func.count(SynchronizationEnrollment.enrollment_id)).filter(
        SynchronizationEnrollment.organization_id == org_id, SynchronizationEnrollment.status == "Active").scalar() or 0
    steps_now = sum(1 for t in treatments if t["state"] in ("Overdue", "Due today"))
    items = [
        _item("transfers_planned_today", "Transfers planned for today", plans["today"], "/activity",
              f"{plans['upcoming']} upcoming; {plans['stale']} more than 2 days past their day, listed for action"),
        _item("checks_overdue", "Pregnancy checks overdue", checks["overdue"], "/activity",
              f"Including rechecks unresolved after 21 days ({checks['rechecks']} rechecks listed)", attention=True),
        _item("checks_due", "Pregnancy checks due", checks["due"], "/activity",
              f"{checks['second']} cows pregnant at the first check, their second check to schedule"),
        _item("transfer_days", "Transfer days due", len(transfer_days), "/activity",
              "Recipients whose transfer day is today or has passed with no transfer recorded", attention=True),
        _item("recipients_in_sync", "Recipients in synchronization", active, "/treatments",
              f"{_plural(steps_now, 'treatment step')} due today or overdue"),
    ]
    from app.api import inseminations as ai
    from app.models.insemination import InseminationCycle
    if user.role in ai.READ_ROLES:
        cycles = (db.query(InseminationCycle).options(selectinload(InseminationCycle.checks))
                  .filter(InseminationCycle.organization_id == org_id, InseminationCycle.decision == "Inseminated").all())
        states = [ai._state(c, today) for c in cycles]
        waiting = [s for s in states if s[0] in ("Awaiting check", "Recheck") and s[2]]
        items.append(_item("inseminations_awaiting", "Inseminations awaiting a check", len(waiting), "/insemination",
                           f"{sum(1 for s in waiting if s[3])} of them overdue", attention=True))
    return items


def _researcher(db: Session, user: User, today: date) -> list[dict]:
    org_id = user.organization_id
    transfers = db.query(ETTransfer.pc1_result, ETTransfer.follow_up_lost_on).filter(
        ETTransfer.organization_id == org_id).all()
    lost = sum(1 for _, gone in transfers if gone is not None)
    results = [normalize_pregnancy_result(r) for r, gone in transfers if gone is None]
    pregnant, open_ = results.count("Pregnant"), results.count("Open")
    with_result = pregnant + open_
    awaiting = len(results) - with_result
    low, high = _wilson(pregnant, with_result)
    lab = db.query(func.sum(IVFBatch.blastocysts), func.sum(IVFBatch.cleaved_embryos), func.count(IVFBatch.ivf_batch_id)
                   ).filter(IVFBatch.organization_id == org_id, IVFBatch.blastocysts.isnot(None),
                            IVFBatch.cleaved_embryos.isnot(None), IVFBatch.cleaved_embryos > 0).one()
    blasts, cleaved, batches = int(lab[0] or 0), int(lab[1] or 0), int(lab[2] or 0)
    return [
        _item("pregnancy_first_check", "Pregnant at the first check", pregnant, "/analytics/pregnancy",
              "Out of the transfers with a result (Pregnant or Open); Recheck is not a result" if with_result
              else "No transfer has a result yet",
              numerator=pregnant, denominator=with_result, ci_lower=low, ci_upper=high),
        _item("awaiting_result", "Transfers awaiting a result", awaiting, "/analytics/pregnancy",
              "Left out of every rate until a result is recorded, never counted as not pregnant"),
        _item("lost_to_follow_up", "Lost to follow-up", lost, "/analytics/pregnancy",
              "Neither a result nor awaiting one; left out of the rates"),
        _item("blastocyst_rate", "Blastocysts from cleaved embryos", blasts, "/analytics/lab",
              (f"Out of the cleaved embryos, in {batches} IVF batches with both counted; no interval is given, as "
               "embryos of one batch are not independent") if batches else "No batch has both counts recorded",
              numerator=blasts, denominator=cleaved),
    ]


BUILDERS = {"admin": _admin, "organization_admin": _admin, "embryologist": _embryologist,
            "veterinarian": _veterinarian, "researcher": _researcher}


def home(db: Session, user: User, today: Optional[date] = None) -> Optional[dict]:
    """The signed-in role's home, or None for a role that has none (a viewer: FR7.31's results page instead)."""
    role = canonical_role(user.role)
    builder = BUILDERS.get(role)
    if builder is None:
        return None
    today = today or date.today()
    title, subtitle = TITLES["admin" if role == "organization_admin" else role]
    return {"role": role, "title": title, "subtitle": subtitle, "today": today,
            "items": builder(db, user, today)}
