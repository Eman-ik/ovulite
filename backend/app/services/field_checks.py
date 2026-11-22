"""Warnings on a transfer worked out from what is recorded (SRS FR4.16, FR4.17, FR4.22, FR4.25; Phase 7a, DEC-138).

Shown on the transfer, never refused and never stored, like the laboratory's timing flags (FR3.14): each names the
two facts that disagree and the rule. A check whose facts are not both recorded says nothing.

* FR4.16 synchrony: the embryo's age against the recipient's day of her cycle. The embryo's age counts from its IVF
  (fertilization is day 0) to the transfer, or to its freezing for a frozen one (development stops when frozen); the
  recipient's day is the transfer's heat day, or the days since her observed estrus.
* FR4.17 CL side: transferred to the horn opposite the CL. (A recipient with no CL, size 0, is refused unless a reason
  is given: `no_cl_override`, the same override as FR4.18.)
* FR4.22 first check: outside the expected window after the transfer (Appendix F, the worklist's own numbers).
* FR4.25 fetal sex: against the sex the semen was sorted to.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException

from app.services.field_rules import OVERRIDE_REQUIRED
from app.services.worklist import FIRST_CHECK_FROM, FIRST_CHECK_UNTIL

SYNCHRONY_MARGIN_DAYS = 1  # Appendix F: the embryo's age and the recipient's day may differ by this much


def transfer_warnings(t) -> list[str]:
    out: list[str] = []
    embryo = getattr(t, "embryo", None)
    batch = embryo.ivf_batch if embryo is not None and embryo.ivf_batch is not None else None
    # FR4.16
    if batch is not None and batch.ivf_date and t.et_date:
        until = embryo.freezing_date if embryo.freezing_date else t.et_date
        age = (until - batch.ivf_date).days
        day = t.heat_day if t.heat_day is not None else ((t.et_date - t.estrus_date).days if t.estrus_date else None)
        if day is not None and abs(age - day) > SYNCHRONY_MARGIN_DAYS:
            out.append(f"Synchrony: the embryo is day {age} and the recipient day {day} of her cycle, {abs(age - day)} "
                       f"days apart, more than the {SYNCHRONY_MARGIN_DAYS} allowed (FR4.16)")
    # FR4.17
    if t.transfer_side and t.cl_side and t.transfer_side != t.cl_side:
        out.append(f"Transferred to the {t.transfer_side.lower()} side, but the CL is on the {t.cl_side.lower()} side "
                   "(FR4.17)")
    # FR4.22
    if t.pc1_date and t.et_date:
        days = (t.pc1_date - t.et_date).days
        if not FIRST_CHECK_FROM <= days <= FIRST_CHECK_UNTIL:
            out.append(f"First check {days} days after the transfer, outside the expected {FIRST_CHECK_FROM} to "
                       f"{FIRST_CHECK_UNTIL} (FR4.22)")
    # FR4.25
    sorted_to = batch.sorted_sex if batch is not None else None
    if t.fetal_sexing in ("Male", "Female") and sorted_to in ("Male", "Female") and t.fetal_sexing != sorted_to:
        out.append(f"Fetal sex recorded as {t.fetal_sexing}, but the semen was sorted to {sorted_to} (FR4.25)")
    return out


def no_cl_override(cl_measure_mm, reason: Optional[str]) -> Optional[str]:
    """SRS FR4.17: a recipient with no CL (size 0) is ineligible unless the reason the transfer goes ahead is given."""
    if cl_measure_mm is None or float(cl_measure_mm) != 0:
        return None
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(422, detail={
            "code": OVERRIDE_REQUIRED,
            "message": "The recipient has no CL (size 0), which makes her ineligible. Give the reason the transfer goes "
                       "ahead (FR4.17, FR4.18)."})
    return reason
