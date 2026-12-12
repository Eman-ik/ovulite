"""Every rate names its outcome; what is not a result is counted apart (SRS FR7.23, FR4.20; Phase 4e, DEC-132).

The first-check rate is the "PC1 pregnancy rate": Pregnant over Pregnant plus Open at the first check. Three kinds of
transfer are left out of its denominator and each is counted on its own:

* recheck: the first check could not decide (a Recheck result);
* awaiting: no result recorded yet;
* lost to follow-up: the recipient could not be checked (sold, died, moved; migration 033). It is neither a result nor
  awaiting one, and no check follows.

The dashboard, the analytics KPIs and the public figures read their counts here, so the three never disagree on what a
denominator holds. The retained rate (pregnant still at the latest check) and the calving rate are named the same way
where they are shown (`/vet/retention`, `/viewer/results`).
"""
from __future__ import annotations

from typing import Iterable, Optional

from app.services.pregnancy_results import OPEN, PREGNANT, RECHECK, normalize_pregnancy_result
from app.services.transfer_labels import failed

PC1_RATE = "PC1 pregnancy rate"
RETAINED_RATE = "Retained rate"
CALVING_RATE = "Calving rate"


def first_check(transfers: Iterable) -> dict:
    """The PC1 pregnancy rate with its counts. `transfers` are ETTransfer rows (or anything with `pc1_result` and
    `follow_up_lost_on`). `rate` is a fraction, None when no transfer has a result: never 0 (FR7.21)."""
    counts = {"transfers": 0, "pregnant": 0, "open": 0, "with_result": 0, "recheck": 0, "awaiting": 0,
              "lost_to_follow_up": 0, "failed_transfer": 0}
    for t in transfers:
        counts["transfers"] += 1
        if getattr(t, "follow_up_lost_on", None) is not None:
            # DEC-186: a failed transfer (embryo not deposited) is left out too, and counted on its own.
            counts["failed_transfer" if failed(t) else "lost_to_follow_up"] += 1
            continue
        result = normalize_pregnancy_result(t.pc1_result)
        if result == PREGNANT:
            counts["pregnant"] += 1
        elif result == OPEN:
            counts["open"] += 1
        elif result == RECHECK:
            counts["recheck"] += 1
        else:
            counts["awaiting"] += 1
    counts["with_result"] = counts["pregnant"] + counts["open"]
    counts["rate"] = rate(counts["pregnant"], counts["with_result"])
    counts["rate_name"] = PC1_RATE
    return counts


def rate(numerator: int, denominator: int) -> Optional[float]:
    return round(numerator / denominator, 4) if denominator else None


def left_out(counts: dict) -> list[str]:
    """What the denominator leaves out, as words for a screen: ["3 recheck", "12 awaiting a result", ...]."""
    words = (("recheck", "recheck"), ("awaiting", "awaiting a result"), ("lost_to_follow_up", "lost to follow-up"),
             ("failed_transfer", "failed transfer (embryo not deposited)"))
    return [f"{counts[key]} {text}" for key, text in words if counts.get(key)]
