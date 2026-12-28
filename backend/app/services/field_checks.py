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
* FR4.13 a fresh embryo's age (DEC-202): past ``FRESH_TRANSFER_WITHIN_DAYS`` after its IVF. Asked before the save too
  (``check_fresh_age``): the person confirms it, since it is almost always a wrong date or a wrong embryo.
* FR4.22 a check dated very early (DEC-206): a first check before ``FIRST_CHECK_FROM`` days, or a second check of a
  pregnancy before ``SECOND_CHECK_FROM``, is saved only when the person confirms it (``check_check_day``, 409
  ``early_check``): a first check on day 3 is a wrong date, not a result. The programme checks at about day 30 and 60
  (the owner, 28 December); in the workbook no first check is before day 26 and no second before day 62.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException

from app.services.field_rules import OVERRIDE_REQUIRED
from app.services.worklist import FIRST_CHECK_FROM, FIRST_CHECK_UNTIL

FRESH_TRANSFER_WITHIN_DAYS = 9  # Appendix F, proposed: the day an embryo can last be frozen (DEC-192), for a transfer too
OLD_FRESH_EMBRYO = "old_fresh_embryo"
SYNCHRONY_MARGIN_DAYS = 1  # Appendix F: the embryo's age and the recipient's day may differ by this much
SECOND_CHECK_FROM = 55  # Appendix F, proposed (DEC-206): a second check of a pregnancy before this day is asked about
EARLY_CHECK = "early_check"


def fresh_age(embryo, et_date) -> Optional[int]:
    """The days from a never-frozen embryo's IVF to its transfer; None when it was frozen or a date is not recorded."""
    batch = embryo.ivf_batch if embryo is not None else None
    if batch is None or batch.ivf_date is None or et_date is None or embryo.freezing_date is not None:
        return None
    return (et_date - batch.ivf_date).days


def check_fresh_age(embryo, et_date, confirmed: bool) -> None:
    """DEC-202: a fresh embryo older than day 9 is transferred only when the person says so (409 ``old_fresh_embryo``)."""
    age = fresh_age(embryo, et_date)
    if confirmed or age is None or age <= FRESH_TRANSFER_WITHIN_DAYS:
        return
    raise HTTPException(409, detail={
        "code": OLD_FRESH_EMBRYO,
        "message": f"Embryo {embryo.code or embryo.embryo_id} would be {age} days old on {et_date.isoformat()} and was "
                   f"never frozen. A fresh embryo is transferred by day {FRESH_TRANSFER_WITHIN_DAYS} after its IVF "
                   f"({embryo.ivf_batch.ivf_date.isoformat()}): check the date and the embryo (FR4.13)."})


def early_check(et_date, when, second: bool) -> Optional[str]:
    """DEC-206: why a check on ``when`` is earlier than the programme checks, or None. ``second`` is a second check of a
    pregnancy (its first check said Pregnant); a recheck after an unresolved first check is a first check still."""
    if et_date is None or when is None:
        return None
    days, limit = (when - et_date).days, SECOND_CHECK_FROM if second else FIRST_CHECK_FROM
    if days >= limit or days < 0:  # a check before its transfer is refused elsewhere (BR4.9), never only asked about
        return None
    which = "second" if second else "first"
    return (f"The {which} check on {when.isoformat()} is {days} days after the transfer ({et_date.isoformat()}). A {which} "
            f"check is made from day {limit} (the programme checks at about day {60 if second else 30}): check the date "
            "(FR4.22).")


def check_check_day(et_date, when, second: bool, confirmed: bool) -> None:
    """DEC-206: refuse a check dated very early unless the person confirms it (409 ``early_check``)."""
    said = None if confirmed else early_check(et_date, when, second)
    if said:
        raise HTTPException(409, detail={"code": EARLY_CHECK, "message": said})


def transfer_warnings(t) -> list[str]:
    out: list[str] = []
    embryo = getattr(t, "embryo", None)
    batch = embryo.ivf_batch if embryo is not None and embryo.ivf_batch is not None else None
    age = fresh_age(embryo, t.et_date)
    if age is not None and age > FRESH_TRANSFER_WITHIN_DAYS:
        out.append(f"Fresh embryo transferred on day {age} after its IVF, past day {FRESH_TRANSFER_WITHIN_DAYS} (FR4.13)")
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
