"""Void instead of delete, deactivate instead of delete (migration 026, DEC-98; SRS FR2.13, FR2.47, DR-12, DR-34).

A clinical record entered in error is voided: kept, with when, by whom and why, and left out of every read by the
``_hide_voided`` rule in ``app/models/mixins.py``. A record that history refers to (an animal, a protocol, a technician)
is deactivated. Nothing clinical is ever deleted. The audit trail records both, as an update of the record.
"""
from datetime import datetime, timezone

from fastapi import HTTPException, Query, status

from app.auth.dependencies import ADMIN_ROLES

VOID_REASON = Query(..., min_length=3, max_length=500,
                    description="Why the record is voided, e.g. 'entered twice' (SRS FR2.47).")
INCLUDE_VOIDED = Query(False, description="Administrators only: read the record even if it is voided (SRS FR2.47).")


def void(record, user, reason: str) -> None:
    """Mark the record voided by `user`, with the reason they gave. The caller commits."""
    reason = reason.strip()
    if len(reason) < 3:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Give the reason the record is voided")
    record.voided_at = datetime.now(timezone.utc)
    record.voided_by_user_id = user.user_id
    record.void_reason = reason


def refuse_while_used(count: int, what: str) -> None:
    """A record others still stand on is not voided under them: their figures would lose their source."""
    if count:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"{count} {what} still depend on this record: void {'it' if count == 1 else 'them'} first")


def voided_view(user, include_voided: bool) -> dict:
    """Execution options for a read: voided records only for administrators who ask (SRS FR2.47)."""
    if include_voided and user.role not in ADMIN_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only administrators see voided records")
    return {"include_voided": bool(include_voided)}
