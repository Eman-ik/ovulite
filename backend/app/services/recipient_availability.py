"""SRS FR4.15, recipient availability, as the owner decided on 12 November 2026 (DEC-87).

A recipient awaiting a check after her latest transfer cannot receive an embryo or start a new protocol. A recipient
whose latest transfer is recorded Pregnant, with no calving or loss recorded, is held for GESTATION_HOLD_DAYS after that
transfer. After that she is no longer held, because this programme records few outcomes (23 recorded against 263
pregnancies in the imported data, 22 of them without a date; an undated outcome frees her too) and recipients are
used again; the transfer is accepted with a notice asking for the calving or loss. The vet
team is asked to confirm the period (docs/review/VET_QUESTIONS.md).

"Latest" is the recipient's latest transfer on or before the date of the new event, so back-dated entry still works.
"""
from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

from app.models.et_transfer import ETTransfer
from app.models.recipient import Recipient
from app.services.pregnancy_results import normalize_pregnancy_result

GESTATION_HOLD_DAYS = 300  # bovine gestation is about 283 days (DEC-87)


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
    query = db.query(ETTransfer).filter(
        ETTransfer.recipient_id == recipient_id,
        ETTransfer.organization_id == organization_id,
        ETTransfer.et_date.isnot(None),
        ETTransfer.et_date <= on_date,
    )
    if exclude_transfer_id is not None:
        query = query.filter(ETTransfer.transfer_id != exclude_transfer_id)
    latest = query.order_by(ETTransfer.et_date.desc(), ETTransfer.transfer_id.desc()).first()
    if latest is None or latest.calving_record is not None:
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
