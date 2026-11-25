"""A pregnancy lost between checks (SRS FR4.24, FR7.23; Phase 4d).

A transfer Pregnant at one check and Open (or Lost) at a later one lost its pregnancy between them. Worked out from the
checks as recorded, never stored and never overwriting the earlier result: the first check stays the PC1 result
(`sync_first_check` copies only the earliest). Losses that only the imported history shows (pregnant at PC1, open at PC2,
with no checks entered) are questions for the vet team (review flags, FR2.48) until they confirm them, so they are not
counted here: `lost_between` reads entered checks only.
"""
from __future__ import annotations

from datetime import date
from typing import Iterable, Optional

ENDED = ("Open", "Lost")


def lost_between(checks: Iterable[tuple[Optional[date], Optional[str]]]) -> Optional[dict]:
    """The first Pregnant check followed by a later Open or Lost one, as {"pregnant_on", "ended_on", "ended_as"}; None
    when the checks show no loss. `checks` are (date, result) pairs; undated ones cannot be ordered and are skipped."""
    pregnant_on = None
    for when, result in sorted((c for c in checks if c[0] is not None), key=lambda c: c[0]):
        if result == "Pregnant" and pregnant_on is None:
            pregnant_on = when
        elif result in ENDED and pregnant_on is not None and when > pregnant_on:
            return {"pregnant_on": pregnant_on, "ended_on": when, "ended_as": result}
    return None


def sync_first_check(db, transfer) -> None:
    """Mirror the earliest check onto the legacy pc1 columns.

    Called after every write. Keeps the denormalised view consistent without
    making callers of those columns aware the new table exists.
    """
    from app.models.pregnancy_check import PregnancyCheck

    earliest = (
        db.query(PregnancyCheck)
        .filter(PregnancyCheck.transfer_id == transfer.transfer_id)
        .order_by(PregnancyCheck.check_date)
        .first()
    )
    if earliest is None:
        # Deliberately leaves pc1_* alone rather than nulling it. Migration
        # 013 could only backfill transfers that had a pc1_*date*, and 180 of
        # this dataset's rows carry a pc1_result with no date — so "no checks"
        # does not imply "no diagnosis was ever recorded". Clearing the column
        # here would destroy those results the first time someone added and
        # then removed a check.
        return

    transfer.pc1_date = earliest.check_date
    # "Lost" has no legacy equivalent; the earliest check is never a loss in
    # practice, but map it to Open rather than writing a value the legacy
    # readers' normaliser would silently drop.
    transfer.pc1_result = "Open" if earliest.result == "Lost" else earliest.result
