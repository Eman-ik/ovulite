"""When a period's outcomes are still arriving (SRS FR7.22).

A record without its outcome is counted as awaiting and left out of the rate. A trend's period is marked incomplete
while such a record is recent enough that its outcome may still come, so the latest periods never look like failures.
"""
from datetime import date, timedelta
from typing import Optional

# SRS Appendix F: the first pregnancy check is expected 25 to 60 days after the transfer (FR4.22).
PC1_RESULTS_ARRIVE_WITHIN_DAYS = 60
# The dashboard's in-culture estimate (operations tiles): a batch from the last 7 days may still be counted, as
# blastocysts are counted by day 7.
LAB_RESULTS_ARRIVE_WITHIN_DAYS = 7


def still_arriving(record_date: Optional[date], within_days: int, today: Optional[date] = None) -> bool:
    """True when a record of this date that has no outcome yet may still get one."""
    if record_date is None:
        return False
    return record_date >= (today or date.today()) - timedelta(days=within_days)
