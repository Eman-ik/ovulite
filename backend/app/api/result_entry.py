"""Entering and correcting pregnancy results on one page (owner, 25 November, DEC-146): app/services/result_entry.py."""
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.auth.dependencies import ET_WRITE_ROLES, require_role
from app.database import get_db
from app.models.user import User
from app.services import result_entry
from app.services.record_dates import check_record_date

router = APIRouter()
Result = Literal["Pregnant", "Open", "Recheck"]


class ResultChange(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    transfer_id: int
    version: Optional[int] = Field(None, ge=1)
    pc1_result: Optional[Result] = None
    pc1_date: Optional[date] = None
    pc2_result: Optional[Result] = None
    pc2_date: Optional[date] = None
    confirm_early: bool = False  # DEC-206: a check dated very early, confirmed by the person

    @field_validator("pc1_date", "pc2_date")
    @classmethod
    def _check_dates(cls, value: Optional[date]) -> Optional[date]:
        return check_record_date(value, "A check's date")


class ResultChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    # DEC-181: a reason only where a recorded result or date is changed; a first result entered needs none.
    reason: Optional[str] = Field(None, max_length=500)
    changes: list[ResultChange] = Field(min_length=1, max_length=200)


@router.get("/results")
def list_results(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> list[dict]:
    """Every transfer with its first and second check as recorded."""
    return result_entry.rows(db, current_user.organization_id)


@router.post("/results")
def save_results(payload: ResultChanges, db: Session = Depends(get_db),
                 current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> dict:
    """Each change is kept as a correction with the reason given. A transfer that cannot take its change is refused by
    itself, with why; the others are saved, together, once."""
    ids = [c.transfer_id for c in payload.changes]
    if len(ids) != len(set(ids)):
        raise HTTPException(422, "A transfer is listed twice")
    saved, refused = [], []
    for change in payload.changes:
        try:
            saved.append(result_entry.apply(db, current_user, change.model_dump(exclude_none=True),
                                            (payload.reason or "").strip()))
        except HTTPException as error:
            detail = error.detail
            refused.append({"transfer_id": change.transfer_id,
                            "message": detail.get("message") if isinstance(detail, dict) else detail,
                            "code": detail.get("code") if isinstance(detail, dict) else None})
    db.commit()
    return {"saved": saved, "refused": refused}
