"""Review flags' lifecycle (SRS FR2.48, UC-31, §3.12.13; migration 032, DEC-104).

An import records an open question instead of resolving it. Here it becomes a record: a veterinarian or an
administrator records the vet team's answer (Open → Answered); an administrator records the action taken and closes it
(Answered → Closed), or closes it as "not an issue" with a reason. Nothing is closed, merged or reclassified
automatically. Audited (app/services/audit.py).
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.case_metadata import CaseMetadata
from app.models.review_flag import ANSWERED, CLOSED, OPEN, ReviewFlag
from app.models.user import User


def source_key(transfer_id: int, kind: str, detail: str) -> str:
    """The same key migration 032 used when it copied the flags, so a re-import never copies one twice."""
    digest = hashlib.sha1((detail or "").encode("utf-8")).hexdigest()[:16]
    return f"transfer:{transfer_id}|{kind}|{digest}"[:300]


def sync_from_cases(db: Session, organization_id: int) -> int:
    """Copy the import's questions on transfers (case_metadata.data.review_flags) that are not records yet, as Open."""
    known = {k for (k,) in db.query(ReviewFlag.source_key).filter(ReviewFlag.organization_id == organization_id)}
    added = 0
    for transfer_id, data in db.query(CaseMetadata.transfer_id, CaseMetadata.data).filter(
            CaseMetadata.organization_id == organization_id, CaseMetadata.transfer_id.isnot(None)):
        for flag in (data or {}).get("review_flags") or []:
            if not isinstance(flag, dict) or not flag.get("kind"):
                continue
            key = source_key(transfer_id, flag["kind"], flag.get("detail") or "")
            if key in known:
                continue
            known.add(key)
            db.add(ReviewFlag(organization_id=organization_id, record_type="transfer", transfer_id=transfer_id,
                              kind=str(flag["kind"])[:60], detail=flag.get("detail"), source="import",
                              source_key=key, status=OPEN))
            added += 1
    db.flush()
    return added


def unresolved_per_transfer(db: Session, organization_id: int, transfer_ids) -> dict[int, int]:
    """Flags not yet closed, per transfer."""
    if not transfer_ids:
        return {}
    rows = (db.query(ReviewFlag.transfer_id, func.count(ReviewFlag.flag_id))
            .filter(ReviewFlag.organization_id == organization_id, ReviewFlag.transfer_id.in_(list(transfer_ids)),
                    ReviewFlag.status != CLOSED)
            .group_by(ReviewFlag.transfer_id))
    return {transfer_id: count for transfer_id, count in rows}


def owned(db: Session, user: User, flag_id: int) -> ReviewFlag:
    flag = db.query(ReviewFlag).filter(ReviewFlag.flag_id == flag_id,
                                       ReviewFlag.organization_id == user.organization_id).first()
    if flag is None:
        raise HTTPException(404, "Review flag not found")
    return flag


def _words(text: Optional[str], what: str) -> str:
    text = (text or "").strip()
    if len(text) < 3:
        raise HTTPException(422, f"Write {what}.")
    return text


def answer(db: Session, user: User, flag_id: int, text: str) -> ReviewFlag:
    """Open → Answered: the vet team's answer, as given."""
    flag = owned(db, user, flag_id)
    if flag.status != OPEN:
        raise HTTPException(409, f"This flag is {flag.status}; only an Open flag takes the vet team's answer.")
    flag.answer = _words(text, "the vet team's answer")
    flag.answered_by_user_id, flag.answered_at, flag.status = user.user_id, datetime.now(timezone.utc), ANSWERED
    db.flush()
    return flag


def close(db: Session, user: User, flag_id: int, action_taken: str, not_an_issue: bool) -> ReviewFlag:
    """Answered → Closed with the action taken; or Open/Answered → Closed as "not an issue", with the reason."""
    flag = owned(db, user, flag_id)
    if flag.status == CLOSED:
        raise HTTPException(409, "This flag is already closed.")
    if flag.status == OPEN and not not_an_issue:
        raise HTTPException(409, "Record the vet team's answer first, or close the flag as not an issue, saying why.")
    flag.action_taken = _words(action_taken, "why it is not an issue" if not_an_issue else "the action taken")
    flag.not_an_issue = bool(not_an_issue)
    flag.closed_by_user_id, flag.closed_at, flag.status = user.user_id, datetime.now(timezone.utc), CLOSED
    db.flush()
    return flag
