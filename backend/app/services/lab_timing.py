"""SRS FR3.14 (the Must gaps, step 20b): timing that cannot be right is flagged, never refused.

Three checks, worked out from the records each time they are read. Nothing is stored, so correcting a date or the
fresh/frozen entry clears its flag, and a record imported before the checks existed is flagged too.

- A look at an embryo whose day does not fit its IVF date. ``EmbryoObservation.day_number`` is the day since
  fertilisation, the IVF batch's date being day 0, so a look recorded as day 7 must be dated seven days after it.
- An embryo recorded as frozen and transferred fewer than ``FROZEN_MIN_DAYS_AFTER_OPU`` days after its OPU. A fresh
  embryo is transferred 7 to 9 days after OPU (the imported transfers), so a frozen one that soon could not have been
  frozen and thawed: the record most likely says Frozen for a fresh embryo, or carries the wrong OPU or transfer date.
- An IVM batch whose incubation lasted outside ``IVM_HOURS``.

Missing values are never flagged: an unknown date or duration is not an implausible one. The thresholds are proposed
(SRS Appendix F, DEC-119) until the laboratory confirms them.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

FROZEN_MIN_DAYS_AFTER_OPU = 10
IVM_HOURS = (Decimal(18), Decimal(30))


def _days(n: int) -> str:
    if n == 0:
        return "the same day as"
    return f"{abs(n)} day{'' if abs(n) == 1 else 's'} {'after' if n > 0 else 'before'}"


def look_day(day_number: int | None, observation_date: date | None, ivf_date: date | None) -> str | None:
    """The flag for a look whose day does not fit its IVF date, or None."""
    if day_number is None or observation_date is None or ivf_date is None:
        return None
    days = (observation_date - ivf_date).days
    if days == day_number:
        return None
    return (f"Recorded as day {day_number}, but {observation_date.isoformat()} is {_days(days)} the IVF batch's date "
            f"({ivf_date.isoformat()}, day 0): the day or the date is wrong (SRS FR3.14).")


def frozen_too_soon(fresh_or_frozen: str | None, opu_date: date | None, et_date: date | None) -> str | None:
    """The flag for a frozen embryo transferred too soon after its OPU to have been frozen, or None."""
    if (fresh_or_frozen or "").strip().lower() != "frozen" or opu_date is None or et_date is None:
        return None
    days = (et_date - opu_date).days
    if days >= FROZEN_MIN_DAYS_AFTER_OPU:
        return None
    return (f"The embryo is recorded as frozen, but the transfer is {_days(days)} its OPU ({opu_date.isoformat()}): "
            f"too soon to have been frozen and thawed (a fresh embryo goes 7 to 9 days after OPU). Fresh or frozen, "
            f"or one of the dates, is wrong (SRS FR3.14).")


def ivm_duration(incubation_hours: Decimal | float | None) -> str | None:
    """The flag for an IVM incubation outside its normal range, or None."""
    if incubation_hours is None:
        return None
    hours = Decimal(str(incubation_hours))
    low, high = IVM_HOURS
    if low <= hours <= high:
        return None
    return (f"Maturation recorded as {hours.normalize():f} hours, outside the usual {low} to {high} hours: check the "
            f"duration (SRS FR3.14).")


def _flags(*found: str | None) -> list[str]:
    return [flag for flag in found if flag]


def observation_flags(observation) -> list[str]:
    """A look at an embryo (``EmbryoObservation``), checked against its embryo's IVF batch."""
    embryo = observation.embryo
    batch = embryo.ivf_batch if embryo is not None else None
    return _flags(look_day(observation.day_number, observation.observation_date, batch.ivf_date if batch else None))


def transfer_flags(transfer) -> list[str]:
    """An embryo transfer (``ETTransfer``), checked against its embryo and the embryo's OPU session."""
    embryo = transfer.embryo
    if embryo is None:
        return []
    opu_date = embryo.opu_date or (embryo.opu_session.opu_date if embryo.opu_session else None)
    return _flags(frozen_too_soon(embryo.fresh_or_frozen, opu_date, transfer.et_date))


def ivm_flags(batch) -> list[str]:
    """An IVM batch (``IVMBatch``)."""
    return _flags(ivm_duration(batch.incubation_hours))
