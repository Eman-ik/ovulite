"""One account per email address, whatever its letter case (SRS FR1.11; Phase 4a, migration 045).

Every path that sets an email checks here first (sign-up, an administrator's new account or edit, an invitation's
acceptance), so the person is told plainly; the unique index on lower(email) holds it in the database as well.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.user import User

TAKEN = "An account with this email address already exists, in whatever letter case (SRS FR1.11)."


def refuse_if_taken(db: Session, email: Optional[str], exclude_user_id: Optional[int] = None) -> None:
    if not email or not email.strip():
        return
    query = db.query(User.user_id).filter(func.lower(User.email) == email.strip().lower())
    if exclude_user_id is not None:
        query = query.filter(User.user_id != exclude_user_id)
    if query.first() is not None:
        raise HTTPException(status_code=409, detail=TAKEN)
