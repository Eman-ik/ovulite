"""SRS FR4.28: transfer, check, loss and calving dates are not in the future, nor before 1 January 2000.

Back-dated entry is allowed. Used by the input schemas only: a stored row that breaks the rule is still read back
(responses carry no rules; see CLAUDE.md, "Keep validators off response models").
"""
from datetime import date
from typing import Optional

EARLIEST_RECORD_DATE = date(2000, 1, 1)


def check_record_date(value: Optional[date], what: str) -> Optional[date]:
    """Return the date, or raise ValueError naming the rule it breaks."""
    if value is None:
        return None
    if value > date.today():
        raise ValueError(f"{what} cannot be in the future")
    if value < EARLIEST_RECORD_DATE:
        raise ValueError(f"{what} cannot be before 1 January 2000")
    return value
