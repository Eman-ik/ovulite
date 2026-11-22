"""A pregnancy lost between checks (SRS FR4.24, FR7.23; Phase 4d).

A transfer Pregnant at one check and Open (or Lost) at a later one lost its pregnancy between them. Worked out from the
checks as recorded, never stored and never overwriting the earlier result: the first check stays the PC1 result
(`_sync_pc1` copies only the earliest). Losses that only the imported history shows (pregnant at PC1, open at PC2,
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
