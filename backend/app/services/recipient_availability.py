"""SRS FR4.15, recipient availability, as the owner decided on 12 November 2026 (DEC-87).

A recipient awaiting a check after her latest transfer cannot receive an embryo or start a new protocol. A recipient
whose latest transfer is recorded Pregnant, with no calving or loss recorded, is held for GESTATION_HOLD_DAYS after that
transfer. After that she is no longer held, because this programme records few outcomes (23 recorded against 263
pregnancies in the imported data, 22 of them without a date; an undated outcome frees her too) and recipients are
used again; the transfer is accepted with a notice asking for the calving or loss. The vet
team is asked to confirm the period (docs/review/VET_QUESTIONS.md).

"Latest" is the recipient's latest transfer on or before the date of the new event, so back-dated entry still works.

Inseminations count too (FR4.35): a cow inseminated within INSEMINATION_HOLD_DAYS without a later Open result, or
recorded pregnant from an insemination, cannot receive an embryo, start a protocol or be inseminated again. Imported
cycles name the cow by tag only, so a cycle is hers by her record or by her tag. A transfer whose recipient was lost to
follow-up (sold, died, moved; migration 033) holds her no longer.
"""
from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

from app.models.et_transfer import ETTransfer
from app.models.insemination import InseminationCheck, InseminationCycle
from app.models.insemination_calving import InseminationCalving
from app.models.recipient import Recipient
from app.services import animal_status
from app.services.pregnancy_results import normalize_pregnancy_result

GESTATION_HOLD_DAYS = 300  # bovine gestation is about 283 days (DEC-87)
INSEMINATION_HOLD_DAYS = 60  # SRS FR4.35's default; the vet team may change it


def _label(t: ETTransfer) -> str:
    # Same wording as et_label() in app/api/transfers.py, which imports this module.
    return f"ET {t.et_number}" if t.et_number is not None else f"Transfer record {t.transfer_id} (no ET number)"


def _latest_result(t: ETTransfer) -> Optional[str]:
    """The latest recorded result of a transfer: Pregnant, Open, Recheck, Lost, or None when nothing is recorded."""
    checks = sorted((c for c in t.pregnancy_checks if c.check_date is not None), key=lambda c: c.check_date)
    if checks:
        last = checks[-1].result
        return "Lost" if last == "Lost" else normalize_pregnancy_result(last)
    return normalize_pregnancy_result(t.pc2_result) or normalize_pregnancy_result(t.pc1_result)


def recipient_availability(
    db: Session, recipient_id: Optional[int], organization_id: int, on_date: Optional[date],
    exclude_transfer_id: Optional[int] = None,
) -> tuple[Optional[str], Optional[str]]:
    """(refusal, notice) for giving this recipient an embryo, or starting a protocol, on `on_date`.

    The refusal names the blocking transfer (FR4.15). A notice does not block.
    """
    if recipient_id is None or on_date is None:
        return None, None
    # FR2.27: sold or moved, died, culled or deactivated, from her status date on.
    gone = animal_status.unavailable(db.get(Recipient, recipient_id), on_date)
    if gone:
        return gone, None
    refusal, notice = _transfer_hold(db, recipient_id, organization_id, on_date, exclude_transfer_id)
    if refusal:
        return refusal, notice
    return _insemination_hold(db, recipient_id, organization_id, on_date), notice


def _insemination_hold(db: Session, recipient_id: int, organization_id: int, on_date: date) -> Optional[str]:
    """The refusal for a cow inseminated recently without a later Open result, or pregnant from an insemination."""
    recipient = db.get(Recipient, recipient_id)
    if recipient is None:
        return None
    cycle = (db.query(InseminationCycle)
             .filter(InseminationCycle.organization_id == organization_id,
                     InseminationCycle.decision == "Inseminated",
                     InseminationCycle.insemination_date.isnot(None),
                     InseminationCycle.insemination_date <= on_date,
                     (InseminationCycle.recipient_id == recipient_id) | (InseminationCycle.animal_tag == recipient.tag_id))
             .order_by(InseminationCycle.insemination_date.desc(), InseminationCycle.cycle_id.desc()).first())
    if cycle is None:
        return None
    # FR4.32 (Phase 4d, migration 047): a calving or loss recorded for that insemination ends the hold, as a transfer's
    # calving record does. Before 048 there was no way to record one, and the refusal below asked for it.
    if db.query(InseminationCalving.calving_id).filter(InseminationCalving.cycle_id == cycle.cycle_id).first():
        return None
    last = (db.query(InseminationCheck.result)
            .filter(InseminationCheck.cycle_id == cycle.cycle_id, InseminationCheck.check_date.isnot(None))
            .order_by(InseminationCheck.check_date.desc()).first())
    result = last[0] if last else None
    where = f"insemination {cycle.code or cycle.cycle_id} ({cycle.insemination_date.isoformat()})"
    days = (on_date - cycle.insemination_date).days
    if result in ("Open", "Lost"):
        return None
    if result == "Pregnant":
        if days <= GESTATION_HOLD_DAYS:
            return (f"Cow {recipient.tag_id} is recorded pregnant from {where}. She cannot receive an embryo, start a "
                    "protocol or be inseminated until a calving or a loss is recorded.")
        return None
    if days <= INSEMINATION_HOLD_DAYS:
        return (f"Cow {recipient.tag_id} was inseminated on {cycle.insemination_date.isoformat()} ({where}) with no "
                f"Open result since; she may be pregnant. Record that insemination's check first (FR4.35).")
    return None


def _transfer_hold(db: Session, recipient_id: int, organization_id: int, on_date: date,
                   exclude_transfer_id: Optional[int]) -> tuple[Optional[str], Optional[str]]:
    query = db.query(ETTransfer).filter(
        ETTransfer.recipient_id == recipient_id,
        ETTransfer.organization_id == organization_id,
        ETTransfer.et_date.isnot(None),
        ETTransfer.et_date <= on_date,
    )
    if exclude_transfer_id is not None:
        query = query.filter(ETTransfer.transfer_id != exclude_transfer_id)
    latest = query.order_by(ETTransfer.et_date.desc(), ETTransfer.transfer_id.desc()).first()
    if latest is None or latest.calving_record is not None or latest.follow_up_lost_on is not None:
        return None, None

    recipient = db.get(Recipient, recipient_id)
    tag = recipient.tag_id if recipient is not None else f"#{recipient_id}"
    where = f"{_label(latest)} ({latest.et_date.isoformat()})"
    result = _latest_result(latest)
    if result in ("Open", "Lost"):
        return None, None
    if result == "Pregnant":
        days = (on_date - latest.et_date).days
        if days <= GESTATION_HOLD_DAYS:
            return (f"Recipient {tag} is recorded pregnant from {where}. She cannot receive an embryo or start a "
                    f"protocol until a calving or a loss is recorded for that transfer."), None
        return None, (f"Recipient {tag} was recorded pregnant from {where}, {days} days earlier, and no calving or loss "
                      f"is recorded. Record that transfer's outcome.")
    return (f"Recipient {tag} is awaiting a pregnancy check for {where}. Record its result before giving her "
            f"another embryo or starting a protocol."), None
