"""Entering and correcting the first and second pregnancy check of many transfers on one page (SRS FR4.13, FR2.46;
owner, 25 November, DEC-146).

Each transfer is listed with both checks as they are recorded now. A result or date entered where none was recorded needs
no reason (DEC-181); a change of a recorded one is an ordinary correction: it needs a reason, the old and new values are
kept (`corrections.note_corrections`), the first check's result reaches the predictions that
had recorded the old one, and a transfer changed by someone else since the page was opened is refused. Nothing here
decides a result: only the person who enters it does.

The first check is the earliest entered check, or the register's pc1 fields where no check was entered; the second is the
next one, or the pc2 fields. A transfer with entered checks keeps both in step.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.models.calving_record import CalvingRecord
from app.models.et_transfer import ETTransfer
from app.models.pregnancy_check import PregnancyCheck
from app.models.record_correction import RecordCorrection
from app.models.user import User
from app.services import worklist
from app.services.corrections import follow_outcome, note_corrections
from app.services.field_checks import check_check_day
from app.services.pregnancy_course import sync_first_check
from app.services.versions import check_version

RESULTS = ("Pregnant", "Open", "Recheck")


def _checks(db: Session, transfer_ids: list[int]) -> dict[int, list[PregnancyCheck]]:
    found: dict[int, list[PregnancyCheck]] = {}
    for check in (db.query(PregnancyCheck).filter(PregnancyCheck.transfer_id.in_(transfer_ids))
                  .order_by(PregnancyCheck.check_date, PregnancyCheck.check_id)):
        found.setdefault(check.transfer_id, []).append(check)
    return found


def _first(t: ETTransfer, checks: list[PregnancyCheck]) -> tuple[Optional[str], Optional[date]]:
    return (checks[0].result, checks[0].check_date) if checks else (t.pc1_result, t.pc1_date)


def _second(t: ETTransfer, checks: list[PregnancyCheck]) -> tuple[Optional[str], Optional[date]]:
    return (checks[1].result, checks[1].check_date) if len(checks) > 1 else (t.pc2_result, t.pc2_date)


def rows(db: Session, org_id: int) -> list[dict]:
    """Every transfer with both checks as recorded, newest transfer first."""
    transfers = (db.query(ETTransfer).options(joinedload(ETTransfer.recipient))
                 .filter(ETTransfer.organization_id == org_id)
                 .order_by(ETTransfer.et_date.desc(), ETTransfer.transfer_id.desc()).all())
    checks = _checks(db, [t.transfer_id for t in transfers]) if transfers else {}
    corrected = {tid for (tid,) in db.query(RecordCorrection.transfer_id).filter(
        RecordCorrection.organization_id == org_id, RecordCorrection.transfer_id.isnot(None),
        RecordCorrection.field.in_(("pc1_result", "pc2_result", "result"))).distinct()}
    due = {c["transfer_id"]: c for c in worklist.transfer_checks(db, org_id, date.today())}  # the worklist's own rule (DEC-203)
    out = []
    for t in transfers:
        check = due.get(t.transfer_id)
        mine = checks.get(t.transfer_id, [])
        first, first_on = _first(t, mine)
        second, second_on = _second(t, mine)
        out.append({"transfer_id": t.transfer_id, "version": t.version, "et_number": t.et_number,
                    "recipient_tag": t.recipient.tag_id if t.recipient else None, "et_date": t.et_date,
                    "farm": t.farm_location, "pc1_result": first, "pc1_date": first_on, "pc2_result": second,
                    "pc2_date": second_on, "corrected": t.transfer_id in corrected,
                    "lost_to_follow_up": t.follow_up_lost_on is not None,
                    "failed_transfer": t.follow_up_lost_reason == "Failed",  # DEC-186
                    "due": check["kind"] if check else None, "due_state": check["state"] if check else None,
                    "order_code": check["order_code"] if check else None})
    return out


def _refuse(message: str, status: int = 422) -> None:
    raise HTTPException(status, message)


def apply(db: Session, user: User, change: dict, reason: str) -> int:
    """One transfer's new results. Every refusal comes before anything is set. Returns the transfer's id.

    `change` has transfer_id, version and any of pc1_result, pc1_date, pc2_result, pc2_date, and confirm_early: a check
    dated very early is saved only when the person confirmed it (DEC-206)."""
    t = (db.query(ETTransfer).filter(ETTransfer.transfer_id == change["transfer_id"],
                                     ETTransfer.organization_id == user.organization_id).first())
    if t is None:
        _refuse("Transfer not found in your organization", 404)
    check_version(db, t, change.get("version"))
    if t.follow_up_lost_on is not None:
        _refuse("This transfer is lost to follow-up, so it takes no result", 409)
    checks = _checks(db, [t.transfer_id]).get(t.transfer_id, [])
    old_first, old_first_on = _first(t, checks)
    old_second, old_second_on = _second(t, checks)
    first, first_on = change.get("pc1_result") or old_first, change.get("pc1_date") or old_first_on
    second, second_on = change.get("pc2_result") or old_second, change.get("pc2_date") or old_second_on
    if (first, first_on, second, second_on) == (old_first, old_first_on, old_second, old_second_on):
        _refuse("Nothing is changed for this transfer")
    for when, what in ((first_on, "first"), (second_on, "second")):
        if when and t.et_date and when < t.et_date:
            _refuse(f"The {what} check ({when.isoformat()}) cannot be dated before its transfer ({t.et_date.isoformat()})")
    if first_on and second_on and second_on <= first_on:
        _refuse(f"The second check must be after the first ({first_on.isoformat()})")
    if second and not first:
        _refuse("Record the first check before the second")
    if first_on and not first:
        _refuse("Choose the first check's result before its date")
    if second_on and not second:
        _refuse("Choose the second check's result before its date")
    if change.get("pc1_result") or change.get("pc2_result"):
        if first == "Open" and second == "Pregnant":
            _refuse("A cow that is not pregnant at the first check is not pregnant at the second from the same transfer: "
                    "correct both checks")
        if first != old_first and old_first == "Pregnant" and t.fetal_sexing and second != "Pregnant":
            _refuse("A fetal sex is recorded on this transfer, and only a pregnant cow has one: remove it on the "
                    "transfer's own page first")
        calved = (db.query(CalvingRecord.calving_id).filter(CalvingRecord.transfer_id == t.transfer_id).first())
        if calved and "Pregnant" not in (first, second):
            _refuse("A calving or a loss is recorded for this transfer, so it was pregnant: correct that record first", 409)
    confirmed = bool(change.get("confirm_early"))
    if first_on and first_on != old_first_on:
        check_check_day(t.et_date, first_on, False, confirmed)
    if second_on and second_on != old_second_on and first == "Pregnant":
        check_check_day(t.et_date, second_on, True, confirmed)

    before = t.pc1_result
    if checks:
        _set_check(db, checks[0], first, first_on, reason, user)
        if len(checks) > 1:
            _set_check(db, checks[1], second, second_on, reason, user)
        elif second and second_on and (second, second_on) != (old_second, old_second_on):
            # The second check becomes an entered check of its own, as the checks page makes one.
            db.add(PregnancyCheck(transfer_id=t.transfer_id, organization_id=t.organization_id, check_date=second_on,
                                  result=second, days_post_transfer=(second_on - t.et_date).days if t.et_date else None))
        db.flush()
        _follow_first(db, t, reason, user)
        if t.pc2_result is not None or len(checks) < 2:
            _set_transfer(db, t, {"pc2_result": "Open" if second == "Lost" else second, "pc2_date": second_on}, reason, user)
    else:
        _set_transfer(db, t, {"pc1_result": first, "pc1_date": first_on, "pc2_result": second, "pc2_date": second_on},
                      reason, user)
    db.flush()
    follow_outcome(db, t, before, reason, user)
    return t.transfer_id


def _set_check(db: Session, check: PregnancyCheck, result: Optional[str], when: Optional[date], reason: str, user: User) -> None:
    changes = {k: v for k, v in (("result", result), ("check_date", when)) if v is not None and getattr(check, k) != v}
    if not changes:
        return
    note_corrections(db, check, changes, reason, user)
    for key, value in changes.items():
        setattr(check, key, value)
    if "check_date" in changes and check.transfer is not None and check.transfer.et_date:
        check.days_post_transfer = (check.check_date - check.transfer.et_date).days


def _follow_first(db: Session, t: ETTransfer, reason: str, user: User) -> None:
    """The register's first-check fields follow the earliest entered check, each change kept as a correction too."""
    was = {"pc1_result": t.pc1_result, "pc1_date": t.pc1_date}
    sync_first_check(db, t)
    now = {"pc1_result": t.pc1_result, "pc1_date": t.pc1_date}
    if now != was:
        for key, value in was.items():
            setattr(t, key, value)
        _set_transfer(db, t, now, reason, user)


def _set_transfer(db: Session, t: ETTransfer, values: dict, reason: str, user: User) -> None:
    changes = {k: v for k, v in values.items() if v is not None and getattr(t, k) != v}
    if not changes:
        return
    note_corrections(db, t, changes, reason, user)
    for key, value in changes.items():
        setattr(t, key, value)
