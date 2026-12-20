"""When an insemination's pregnancy check is due (SRS FR4.21, FR4.34; DEC-107 item 2), written once for the inseminations
page, the worklist and the orders list (DEC-203)."""
from __future__ import annotations

from datetime import date
from typing import Optional

from app.models.insemination import InseminationCheck, InseminationCycle

CHECK_DUE_DAYS = 30        # a check is due from 30 days after the insemination
CHECK_OVERDUE_DAYS = 45    # and overdue after 45 with no result (FR4.21, FR4.34)
RECHECK_OVERDUE_DAYS = 21  # an unresolved Recheck is overdue after 21 days (FR4.21's default)


def sorted_checks(cycle: InseminationCycle) -> list[InseminationCheck]:
    return sorted(cycle.checks, key=lambda c: (c.check_date or date.min, c.check_id))


def check_state(cycle: InseminationCycle, today: date) -> tuple[str, Optional[int], bool, bool]:
    """(status, days since the insemination, due, overdue)."""
    if cycle.decision != "Inseminated":
        return cycle.decision, None, False, False
    days = (today - cycle.insemination_date).days if cycle.insemination_date else None
    checks = sorted_checks(cycle)
    if checks:
        last = checks[-1]
        if last.result == "Recheck":
            since = (today - last.check_date).days if last.check_date else 0
            return "Recheck", days, True, since > RECHECK_OVERDUE_DAYS
        return last.result, days, False, False
    if days is None:
        return "Awaiting check", None, False, False
    return "Awaiting check", days, days >= CHECK_DUE_DAYS, days > CHECK_OVERDUE_DAYS
