"""The veterinarian's worklist (SRS FR4.12, FR4.21; Appendix F; demo critical path step 10, DEC-107).

One list of what is due, computed on the server from the records, so the screen and the tests read one rule:

* **treatments**: steps of active synchronization enrolments that are overdue, due today or due within 7 days;
* **transfer days**: active enrolments whose transfer day is today, or has passed with no transfer recorded;
* **pregnancy checks** of transfers, by Appendix F:
  - no result yet: the first check is due from 25 days after the transfer and overdue after 60 (FR4.22's window);
  - the latest check says Recheck: overdue 21 days after it (FR4.21);
  - pregnant at the first check with no later result, no calving or loss, within 300 days of the transfer: listed
    for its second check *to schedule*, with no deadline, because none is set (Appendix F names none, and one is
    not invented here);
  - a transfer lost to follow-up is left out: it takes no check (FR4.20);
* **inseminations** awaiting a check, by their own rules (`app/api/inseminations.py`), for the roles that read
  them; for the others the part is left out, not shown as nothing;
* **insemination steps**: the steps of cycles running an insemination protocol (FR4.33), overdue, due today or within
  7 days, from the same templates as synchronization, for the same roles.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from sqlalchemy.orm import Session, joinedload

from app.models.calving_record import CalvingRecord
from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.et_transfer import ETTransfer
from app.models.pregnancy_check import PregnancyCheck
from app.models.insemination import InseminationCycle
from app.models.protocol import Protocol
from app.models.protocol_step import ProtocolStep
from app.models.recipient_evaluation import RecipientEvaluation
from app.models.synchronization_enrollment import SynchronizationEnrollment
from app.services.pregnancy_results import normalize_pregnancy_result
from app.services import protocol_rules
from app.services.synchronization import build_schedule

FIRST_CHECK_FROM = 25     # Appendix F: the expected first-check window, 25 to 60 days after the transfer
FIRST_CHECK_UNTIL = 60
RECHECK_OVERDUE = 21      # Appendix F: an unresolved recheck is overdue after 21 days (FR4.21)
SECOND_CHECK_WITHIN = 300  # the recipient hold (FR4.15): past it, a pregnancy no longer waits on this list
TREATMENT_AHEAD = 7
OLD_AFTER_DAYS = 14  # DEC-206 (#18): a step overdue longer is folded below today's work, as the bell folds them (DEC-190)
RESOLVED = ("Pregnant", "Open", "Lost")


def _course(transfer: ETTransfer, rows: list[PregnancyCheck]) -> list[tuple[Optional[date], str]]:
    """The transfer's checks in order: the check records, or for older records the transfer's own two fields."""
    if rows:
        return [(r.check_date, r.result) for r in rows]
    out = []
    for when, raw in ((transfer.pc1_date, transfer.pc1_result), (transfer.pc2_date, transfer.pc2_result)):
        result = normalize_pregnancy_result(raw)
        if result:
            out.append((when, result))
    return out


def transfer_checks(db: Session, org_id: int, today: date) -> list[dict]:
    transfers = (db.query(ETTransfer).options(joinedload(ETTransfer.recipient))
                 .filter(ETTransfer.organization_id == org_id, ETTransfer.et_date.isnot(None),
                         ETTransfer.et_date <= today - timedelta(days=FIRST_CHECK_FROM),
                         ETTransfer.follow_up_lost_on.is_(None))
                 .order_by(ETTransfer.et_date, ETTransfer.transfer_id).all())
    ids = [t.transfer_id for t in transfers]
    rows: dict[int, list[PregnancyCheck]] = {}
    calved: set[int] = set()
    if ids:
        for c in (db.query(PregnancyCheck).filter(PregnancyCheck.transfer_id.in_(ids),
                                                  PregnancyCheck.organization_id == org_id)
                  .order_by(PregnancyCheck.check_date, PregnancyCheck.check_id)):
            rows.setdefault(c.transfer_id, []).append(c)
        calved = {t for (t,) in db.query(CalvingRecord.transfer_id).filter(
            CalvingRecord.transfer_id.in_(ids), CalvingRecord.organization_id == org_id)}

    # The order each transfer serves, so a check names it (DEC-175: the order waits on its PC1 and PC2).
    line_ids = {t.order_line_id for t in transfers} - {None}
    orders = {line_id: (order_id, code) for line_id, order_id, code in (
        db.query(ClientOrderLine.line_id, ClientOrder.order_id, ClientOrder.code)
        .join(ClientOrder, ClientOrder.order_id == ClientOrderLine.order_id)
        .filter(ClientOrderLine.line_id.in_(line_ids), ClientOrderLine.organization_id == org_id,
                ClientOrder.organization_id == org_id))} if line_ids else {}

    items = []
    for t in transfers:
        days = (today - t.et_date).days
        course = _course(t, rows.get(t.transfer_id, []))
        resolved = [c for c in course if c[1] in RESOLVED]
        last = course[-1] if course else None
        item = None
        if last and last[1] == "Recheck" and (not resolved or (resolved[0][1] == "Pregnant" and len(resolved) == 1)):
            since = (today - last[0]).days if last[0] else None
            item = {"kind": "recheck", "state": "overdue" if since is not None and since > RECHECK_OVERDUE else "due",
                    "detail": (f"Recheck on {last[0].isoformat()}, unresolved for {since} days" if since is not None
                               else "Recheck recorded without a date, unresolved")}
        elif not resolved:
            item = {"kind": "first", "state": "overdue" if days > FIRST_CHECK_UNTIL else "due",
                    "detail": f"No result {days} days after the transfer"}
        elif (resolved[0][1] == "Pregnant" and len(resolved) == 1 and t.transfer_id not in calved
              and days <= SECOND_CHECK_WITHIN):
            item = {"kind": "second", "state": "to schedule",
                    "detail": (f"Pregnant at the first check{f' on {resolved[0][0].isoformat()}' if resolved[0][0] else ''}; "
                               "no later check recorded")}
        if item:
            items.append({"transfer_id": t.transfer_id, "et_number": t.et_number, "et_date": t.et_date,
                          "recipient_id": t.recipient_id, "recipient_tag": t.recipient.tag_id if t.recipient else None,
                          "farm": t.farm_location, "days_since_transfer": days,
                          "last_check_date": last[0] if last else None, "last_result": last[1] if last else None,
                          "order_id": orders.get(t.order_line_id, (None, None))[0],
                          "order_code": orders.get(t.order_line_id, (None, None))[1], **item})
    order = {"overdue": 0, "due": 1, "to schedule": 2}
    return sorted(items, key=lambda i: (order[i["state"]], -i["days_since_transfer"]))


def schedules(db: Session, org_id: int, today: date) -> tuple[list[dict], list[dict]]:
    """(treatment steps due within the week, transfer days due) from the active enrolments."""
    enrolments = (db.query(SynchronizationEnrollment)
                  .options(joinedload(SynchronizationEnrollment.recipient), joinedload(SynchronizationEnrollment.protocol),
                           joinedload(SynchronizationEnrollment.logs))
                  .filter(SynchronizationEnrollment.organization_id == org_id,
                          SynchronizationEnrollment.status == "Active").all())
    steps_by_protocol: dict[int, list[ProtocolStep]] = {}
    for step in db.query(ProtocolStep).filter(ProtocolStep.organization_id == org_id):
        steps_by_protocol.setdefault(step.protocol_id, []).append(step)
    latest_evaluation: dict[int, str] = {}
    for recipient_id, eligibility in (db.query(RecipientEvaluation.recipient_id, RecipientEvaluation.eligibility)
                                      .filter(RecipientEvaluation.organization_id == org_id)
                                      .order_by(RecipientEvaluation.evaluation_id)):
        latest_evaluation[recipient_id] = eligibility

    treatments, transfer_days = [], []
    for e in enrolments:
        s = build_schedule(e, steps_by_protocol.get(e.protocol_id, []), today)
        for step in s.steps:
            if step.state != "Done" and step.days_from_today <= TREATMENT_AHEAD:
                treatments.append({"enrollment_id": s.enrollment_id, "recipient_id": s.recipient_id,
                                   "recipient_tag": s.recipient_tag, "protocol_name": s.protocol_name,
                                   "step_name": step.step_name, "due_date": step.due_date,
                                   "days_from_today": step.days_from_today, "state": step.state,
                                   "treatment": " · ".join(p for p in (step.drug_name, step.dosage, step.route) if p) or None,
                                   "is_transfer_day": step.is_transfer_day,
                                   "old": step.days_from_today < -OLD_AFTER_DAYS})
        if s.transfer_due_date is not None and s.transfer_due_date <= today and s.transfer_id is None:
            transfer_days.append({"enrollment_id": s.enrollment_id, "recipient_id": s.recipient_id,
                                  "recipient_tag": s.recipient_tag, "protocol_name": s.protocol_name,
                                  "transfer_due_date": s.transfer_due_date,
                                  "state": "today" if s.transfer_due_date == today else "overdue",
                                  "eligibility": latest_evaluation.get(s.recipient_id)})
    # Today's and this week's work first; the old overdue steps after it, oldest last (DEC-206).
    treatments.sort(key=lambda t: (t["old"], -t["days_from_today"] if t["old"] else t["days_from_today"],
                                   t["recipient_tag"] or ""))
    transfer_days.sort(key=lambda t: t["transfer_due_date"])
    return treatments, transfer_days


def insemination_steps(db: Session, org_id: int, today: date) -> list[dict]:
    """FR4.33: steps of the cycles still running an insemination protocol, overdue, due today or within the week."""
    cycles = (db.query(InseminationCycle).options(joinedload(InseminationCycle.treatments))
              .filter(InseminationCycle.organization_id == org_id,
                      InseminationCycle.decision == protocol_rules.OPEN_DECISION,
                      InseminationCycle.protocol_id.isnot(None), InseminationCycle.protocol_start_date.isnot(None))
              .all())
    if not cycles:
        return []
    ids = {c.protocol_id for c in cycles}
    steps: dict[int, list[ProtocolStep]] = {}
    for step in db.query(ProtocolStep).filter(ProtocolStep.organization_id == org_id, ProtocolStep.protocol_id.in_(ids)):
        steps.setdefault(step.protocol_id, []).append(step)
    names = dict(db.query(Protocol.protocol_id, Protocol.name).filter(Protocol.protocol_id.in_(ids)).all())
    out = []
    for c in cycles:
        for s in protocol_rules.insemination_schedule(c, steps.get(c.protocol_id, []), today):
            if s["state"] != "Done" and s["days_from_today"] <= TREATMENT_AHEAD:
                out.append({"cycle_id": c.cycle_id, "recipient_id": c.recipient_id, "animal_tag": c.animal_tag,
                            "protocol_name": names.get(c.protocol_id), "step_name": s["step_name"],
                            "due_date": s["due_date"], "days_from_today": s["days_from_today"], "state": s["state"],
                            "treatment": s["treatment"], "old": s["days_from_today"] < -OLD_AFTER_DAYS})
    out.sort(key=lambda s: (s["old"], -s["days_from_today"] if s["old"] else s["days_from_today"], s["animal_tag"]))
    return out
