"""Field rules (SRS FR4.18, FR4.19, FR4.29; §3.12.3, §3.12.5, §3.12.6; migration 035; demo critical path step 11).

* **Eligibility override (FR4.18).** A transfer to a recipient whose latest evaluation on or before the transfer date
  said Not Recommended is saved only with the reason it went ahead, kept on the transfer and audited with it. The
  frontend's API client asks for the reason when the server answers 422 ``eligibility_override_required``.
* **Planned and cancelled transfers (FR4.19).** A plan reserves an embryo for a recipient on a date; a fresh embryo is
  marked Assigned, a frozen or thawed one keeps its state and is held by the plan. Saving the transfer marks the plan
  Done; another recipient's transfer cannot take a reserved embryo. A cancellation records the reason and the
  embryo's fate as §3.12.3 allows: a frozen embryo never thawed returns to stock; a thawed one is discarded (it is
  never frozen again); a fresh one returns to stock or is discarded. A plan more than 2 days past its day is listed for
  action (Appendix F); none is closed automatically.
* **Treatment cycle outcome (FR4.29).** A cycle ends Transferred when its recipient's transfer is saved; Inseminated,
  Not transferred (with a reason, for example no CL) or Cancelled (with a reason) when the veterinarian ends it. A
  finished cycle is not reopened.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from fastapi import HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.embryo import Embryo
from app.models.planned_transfer import PlannedTransfer
from app.models.recipient import Recipient
from app.models.recipient_evaluation import RecipientEvaluation
from app.models.synchronization_enrollment import SynchronizationEnrollment
from app.services.embryo_bank import is_frozen, leave_bank_if_out, thaw_of
from app.services import embryo_codes
from app.services.recipient_availability import recipient_availability

STALE_AFTER_DAYS = 2  # Appendix F: a reservation is listed for action 2 days after its day
NOT_TRANSFERRED_REASONS = ("No CL", "CL too small", "Sick", "Not presented")  # FR4.29's examples, offered on screen
OVERRIDE_REQUIRED = "eligibility_override_required"
OVERRIDE_REASON = Query(None, max_length=500, description="Why the transfer goes ahead to a recipient whose latest "
                                                           "evaluation said Not Recommended (SRS FR4.18).")


def _tag(db: Session, recipient_id: Optional[int]) -> str:
    tag = db.query(Recipient.tag_id).filter(Recipient.recipient_id == recipient_id).scalar() if recipient_id else None
    return tag or f"record {recipient_id}"


# ── The eligibility override (FR4.18) ───────────────────────────────────────────────────────────────────────────────

def latest_evaluation(db: Session, recipient_id: Optional[int], org_id: int,
                      on_date: Optional[date]) -> Optional[RecipientEvaluation]:
    if recipient_id is None or on_date is None:
        return None
    return (db.query(RecipientEvaluation)
            .filter(RecipientEvaluation.recipient_id == recipient_id, RecipientEvaluation.organization_id == org_id,
                    RecipientEvaluation.evaluation_date <= on_date)
            .order_by(RecipientEvaluation.evaluation_date.desc(), RecipientEvaluation.evaluation_id.desc()).first())


def check_override(db: Session, recipient_id: Optional[int], org_id: int, on_date: Optional[date],
                   reason: Optional[str]) -> Optional[str]:
    """The reason to keep on the transfer, or None when the recipient was not evaluated Not Recommended."""
    evaluation = latest_evaluation(db, recipient_id, org_id, on_date)
    if evaluation is None or evaluation.eligibility != "Not Recommended":
        return None
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(422, detail={
            "code": OVERRIDE_REQUIRED,
            "message": f"Recipient {_tag(db, recipient_id)} was evaluated Not Recommended on "
                       f"{evaluation.evaluation_date.isoformat()}. Give the reason the transfer goes ahead (FR4.18).",
        })
    return reason


# ── Planned transfers (FR4.19) ───────────────────────────────────────────────────────────────────────────────────────

def _open_plan(db: Session, org_id: int, **match) -> Optional[PlannedTransfer]:
    query = db.query(PlannedTransfer).filter(PlannedTransfer.organization_id == org_id,
                                             PlannedTransfer.status == "Planned")
    for field, value in match.items():
        query = query.filter(getattr(PlannedTransfer, field) == value)
    return query.first()


def check_plans(db: Session, embryo_id: Optional[int], recipient_id: Optional[int],
                org_id: int) -> Optional[PlannedTransfer]:
    """Before a transfer is saved: refuse an embryo reserved for another recipient, and a recipient whose plan names
    another embryo. Returns the plan this transfer carries out, if there is one."""
    by_embryo = _open_plan(db, org_id, embryo_id=embryo_id) if embryo_id else None
    if by_embryo and by_embryo.recipient_id != recipient_id:
        raise HTTPException(409, f"Embryo {embryo_codes.name_of(db, embryo_id)} is reserved for recipient {_tag(db, by_embryo.recipient_id)}'s "
                                 f"transfer planned on {by_embryo.planned_date.isoformat()}. Cancel that plan first "
                                 "(FR4.19).")
    by_recipient = _open_plan(db, org_id, recipient_id=recipient_id) if recipient_id else None
    if by_recipient and by_recipient.embryo_id != embryo_id:
        raise HTTPException(409, f"Recipient {_tag(db, recipient_id)} has a transfer planned on "
                                 f"{by_recipient.planned_date.isoformat()} with embryo {embryo_codes.name_of(db, by_recipient.embryo_id)}. Use "
                                 "that embryo, or cancel the plan first (FR4.19).")
    return by_embryo or by_recipient


def carry_out(db: Session, plan: Optional[PlannedTransfer], transfer, user) -> None:
    """The transfer was saved: its plan is Done, and the recipient's active cycle ends Transferred (FR4.29)."""
    if plan is not None:
        plan.status, plan.transfer_id = "Done", transfer.transfer_id
        plan.ended_by_user_id, plan.ended_at = user.user_id, datetime.now(timezone.utc)
    if transfer.recipient_id is None:
        return
    cycle = (db.query(SynchronizationEnrollment)
             .filter(SynchronizationEnrollment.recipient_id == transfer.recipient_id,
                     SynchronizationEnrollment.organization_id == transfer.organization_id,
                     SynchronizationEnrollment.status == "Active").first())
    if cycle is not None:
        cycle.status, cycle.outcome, cycle.transfer_id = "Completed", "Transferred", transfer.transfer_id
        cycle.ended_on = transfer.et_date


def plan_transfer(db: Session, user, recipient_id: int, embryo_id: int, planned_date: date,
                  enrollment_id: Optional[int], notes: Optional[str]) -> PlannedTransfer:
    org_id = user.organization_id
    embryo = db.query(Embryo).filter(Embryo.embryo_id == embryo_id, Embryo.organization_id == org_id).first()
    if embryo is None:
        raise HTTPException(404, "Embryo not found in your organization")
    if db.query(Recipient.recipient_id).filter(Recipient.recipient_id == recipient_id,
                                               Recipient.organization_id == org_id).first() is None:
        raise HTTPException(404, "Recipient not found in your organization")
    if planned_date < date.today():
        raise HTTPException(422, "A transfer is planned for today or a later day.")
    if (planned_date - date.today()).days > 366:
        raise HTTPException(422, "A transfer is planned within a year.")
    if embryo.status not in ("Transferable", "Frozen", "Thawed", "Assigned"):
        raise HTTPException(409, f"Embryo {embryo_codes.label(embryo)} is {embryo.status or 'not ready'}: only a transferable, frozen or "
                                 "thawed embryo is reserved for a transfer.")
    taken = _open_plan(db, org_id, embryo_id=embryo_id)
    if taken is not None:
        raise HTTPException(409, f"Embryo {embryo_codes.label(embryo)} is already reserved for recipient {_tag(db, taken.recipient_id)} "
                                 f"on {taken.planned_date.isoformat()}; an embryo is reserved once (§3.12.3).")
    planned = _open_plan(db, org_id, recipient_id=recipient_id)
    if planned is not None:
        raise HTTPException(409, f"Recipient {_tag(db, recipient_id)} already has a transfer planned on "
                                 f"{planned.planned_date.isoformat()} with embryo {embryo_codes.name_of(db, planned.embryo_id)}.")
    refusal, _notice = recipient_availability(db, recipient_id, org_id, planned_date)
    if refusal:
        raise HTTPException(409, refusal)
    from app.services.order_handoffs import check_recipient_breed  # an order's embryo, a recipient of its breed (DEC-184)
    check_recipient_breed(db, embryo_id, recipient_id, org_id)
    if enrollment_id is not None:
        cycle = db.query(SynchronizationEnrollment).filter(
            SynchronizationEnrollment.enrollment_id == enrollment_id, SynchronizationEnrollment.organization_id == org_id,
            SynchronizationEnrollment.recipient_id == recipient_id, SynchronizationEnrollment.status == "Active").first()
        if cycle is None:
            raise HTTPException(422, "enrollment_id does not identify this recipient's active synchronisation")
    if embryo.status == "Transferable":
        embryo.status = "Assigned"  # a fresh embryo is reserved; a frozen or thawed one is held by the plan itself
    plan = PlannedTransfer(organization_id=org_id, recipient_id=recipient_id, embryo_id=embryo_id,
                           planned_date=planned_date, enrollment_id=enrollment_id, notes=notes,
                           created_by_user_id=user.user_id)
    db.add(plan)
    try:
        db.flush()
    except IntegrityError:  # two people reserving the same embryo at the same moment: one wins (AT-24)
        db.rollback()
        raise HTTPException(409, f"Embryo {embryo_codes.label(embryo)} was reserved by someone else a moment ago.")
    return plan


def cancel_plan(db: Session, user, plan: PlannedTransfer, reason: str, fate: str) -> PlannedTransfer:
    if plan.status != "Planned":
        raise HTTPException(409, f"This planned transfer is {plan.status}; only an open plan is cancelled.")
    embryo = db.query(Embryo).filter(Embryo.embryo_id == plan.embryo_id,
                                     Embryo.organization_id == plan.organization_id).first()
    thawed = embryo.status == "Thawed" or thaw_of(db, embryo) is not None
    frozen = is_frozen(embryo)
    if thawed and fate != "Discarded":
        raise HTTPException(422, f"Embryo {embryo_codes.label(embryo)} was thawed: a thawed embryo is never frozen again, so its "
                                 "fate is Discarded (§3.12.3).")
    if frozen and not thawed and fate != "Returned to stock":
        raise HTTPException(422, f"Embryo {embryo_codes.label(embryo)} is frozen and was never thawed: it returns to stock "
                                 "(§3.12.3).")
    if fate == "Discarded":
        embryo.status, embryo.discarded_reason = "Discarded", f"Planned transfer cancelled: {reason}"
        leave_bank_if_out(embryo)
    elif embryo.status == "Assigned":
        embryo.status = "Frozen" if frozen else "Transferable"
    plan.status, plan.cancel_reason, plan.embryo_fate = "Cancelled", reason, fate
    plan.ended_by_user_id, plan.ended_at = user.user_id, datetime.now(timezone.utc)
    return plan


def plan_state(plan: PlannedTransfer, today: date) -> str:
    """upcoming, today, past (1–2 days after its day) or stale (more than 2: listed for action)."""
    if plan.planned_date > today:
        return "upcoming"
    if plan.planned_date == today:
        return "today"
    return "stale" if (today - plan.planned_date).days > STALE_AFTER_DAYS else "past"


def recipient_gone(plan: PlannedTransfer) -> Optional[str]:
    """Why an open plan's recipient can no longer take it (the review's N7, DEC-186): recorded sold, dead or culled, or
    deactivated, on or before the plan's day. Said at once, on the plan and on the bell of the veterinarians and the
    administrators; never cancelled for them, since a cancellation decides the embryo's fate."""
    if plan.status != "Planned" or plan.recipient is None:
        return None
    from app.services.animal_status import unavailable

    return unavailable(plan.recipient, plan.planned_date)


def plans_with_recipient_gone(db: Session, org_id: int) -> list[tuple[PlannedTransfer, str]]:
    plans = (db.query(PlannedTransfer).join(Recipient, Recipient.recipient_id == PlannedTransfer.recipient_id)
             .filter(PlannedTransfer.organization_id == org_id, PlannedTransfer.status == "Planned",
                     (Recipient.status != "Active") | (Recipient.active.is_(False)))
             .order_by(PlannedTransfer.planned_date, PlannedTransfer.planned_id).all())
    return [(p, why) for p in plans if (why := recipient_gone(p))]


# ── The treatment cycle's outcome (FR4.29) ──────────────────────────────────────────────────────────────────────────

def end_cycle(db: Session, user, cycle: SynchronizationEnrollment, outcome: str, reason: Optional[str],
              ended_on: Optional[date]) -> SynchronizationEnrollment:
    if cycle.status != "Active":
        raise HTTPException(409, f"This cycle ended {cycle.outcome or cycle.status}; a finished cycle is not reopened "
                                 "(§3.12.5).")
    if outcome == "Transferred":
        raise HTTPException(422, "A cycle ends Transferred when its recipient's transfer is saved: record the transfer.")
    reason = (reason or "").strip() or None
    if outcome in ("Not transferred", "Cancelled") and (reason is None or len(reason) < 3):
        raise HTTPException(422, f"Give the reason the cycle ends {outcome} (FR4.29).")
    ended_on = ended_on or date.today()
    if ended_on > date.today():
        raise HTTPException(422, "A cycle cannot end in the future.")
    if ended_on < cycle.start_date:
        raise HTTPException(422, "A cycle cannot end before it started.")
    open_plan = _open_plan(db, cycle.organization_id, recipient_id=cycle.recipient_id)
    if open_plan is not None:
        raise HTTPException(409, f"Recipient {_tag(db, cycle.recipient_id)} has a transfer planned on "
                                 f"{open_plan.planned_date.isoformat()}: cancel it first, with the embryo's fate.")
    cycle.outcome, cycle.outcome_reason, cycle.ended_on = outcome, reason, ended_on
    cycle.status = "Withdrawn" if outcome == "Cancelled" else "Completed"
    if outcome == "Cancelled":
        cycle.withdrawn_reason = reason
    return cycle
