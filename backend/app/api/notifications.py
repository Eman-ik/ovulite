"""Pregnancy checks due, for the bell (DEC-170; SRS FR4.12, FR4.21, FR4.37).

The owner, 8 December: when a first pregnancy check (PC1), a recheck or a second check (PC2) is due, the people who do
or oversee it are told in the bell: veterinarians, embryologists and administrators. What is due is the worklist's own
decision (``app/services/worklist.py``, Appendix F's windows); this only groups it, so the bell, the worklist and the home
pages never disagree. Each group lists the transfers it counts, so the bell can tell a new one from one already cleared.
"""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.user import User
from app.services import worklist

router = APIRouter()

WORKLIST_PAGE = "/activity"


class CheckAlert(BaseModel):
    key: str
    kind: Literal["first", "recheck", "second"]
    state: Literal["overdue", "due", "to schedule"]
    severity: Literal["critical", "warning", "info"]
    title: str
    detail: str
    count: int
    # The transfers counted, by their database key (the bell keeps the ones cleared) and by ET number (shown).
    transfer_ids: list[int]
    et_numbers: list[int | None]
    link: str


class CheckAlerts(BaseModel):
    as_of: date
    alerts: list[CheckAlert]


def _groups() -> tuple[tuple[str, str, str, str, str, str], ...]:
    """(key, kind, state, severity, title, detail), the most pressing first. The windows are the worklist's."""
    return (
        ("pc1_overdue", "first", "overdue", "critical", "First pregnancy check (PC1) overdue",
         f"No result more than {worklist.FIRST_CHECK_UNTIL} days after the transfer."),
        ("recheck_overdue", "recheck", "overdue", "critical", "Recheck overdue",
         f"A recheck still unresolved more than {worklist.RECHECK_OVERDUE} days later."),
        ("pc1_due", "first", "due", "warning", "First pregnancy check (PC1) due",
         f"{worklist.FIRST_CHECK_FROM} to {worklist.FIRST_CHECK_UNTIL} days after the transfer, no result yet."),
        ("recheck_due", "recheck", "due", "warning", "Recheck due", "A recheck was recorded and is not resolved yet."),
        ("pc2_to_schedule", "second", "to schedule", "info", "Second pregnancy check (PC2) to schedule",
         "Pregnant at the first check, and no later check recorded."),
    )


@router.get("/checks", response_model=CheckAlerts)
def checks_due(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> CheckAlerts:
    """Pregnancy checks due today, grouped for the bell. A group with nothing in it is left out."""
    today = date.today()
    rows = worklist.transfer_checks(db, current_user.organization_id, today)
    alerts = []
    for key, kind, state, severity, title, detail in _groups():
        counted = [r for r in rows if r["kind"] == kind and r["state"] == state]
        if counted:
            alerts.append(CheckAlert(key=key, kind=kind, state=state, severity=severity, title=title, detail=detail,
                                     count=len(counted), transfer_ids=[r["transfer_id"] for r in counted],
                                     et_numbers=[r["et_number"] for r in counted], link=WORKLIST_PAGE))
    return CheckAlerts(as_of=today, alerts=alerts)
