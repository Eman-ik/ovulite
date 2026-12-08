import logging
import hashlib
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.database import get_db
from app.schemas.rules import RecordDate, Written
from app.models.literature import LiteratureDocument
from app.models.user import User
from app.services.literature_rag import answer_question, settings, warm_up

logger = logging.getLogger(__name__)

router = APIRouter()


class DocumentInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=3, max_length=500)
    authors: str = Field(min_length=2, max_length=1000)
    year: int = Field(ge=1900, le=2100)
    source_url: HttpUrl
    source_kind: Literal["peer_reviewed", "approved_sop"]
    rights: str = Field(min_length=5, max_length=1000)
    content: str = Field(min_length=100, max_length=200000)


class Retraction(BaseModel):
    """SRS FR9.16: the date and the notice; a null date takes a wrong mark back, with the reason in the note."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    retracted_on: Optional[RecordDate] = None
    note: str = Field(min_length=5, max_length=2000)
    source_url: Optional[HttpUrl] = None


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: Written = Field(min_length=3, max_length=2000)


def organization(user: User) -> int:
    if user.organization_id is None:
        raise HTTPException(403, "An organization is required")
    return user.organization_id


@router.get("/documents")
def documents(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(LiteratureDocument).filter_by(organization_id=organization(user)).order_by(LiteratureDocument.document_id.desc()).all()
    # DEC-170: the page has opened, so a question is likely soon; the models start loading now, without waiting.
    warm_up()
    from app.services.literature_seed import retraction_check
    return {"total": len(rows), "target": 50, "retraction_check": retraction_check(), "items": [
        {key: getattr(row, key) for key in ("document_id", "retracted_on", "retraction_note", "retraction_source", "title", "authors", "year", "source_url", "source_kind", "rights", "created_by", "created_at")}
        for row in rows]}


@router.post("/documents", status_code=201)
def add_document(payload: DocumentInput, db: Session = Depends(get_db),
                 user: User = Depends(require_role("admin", "organization_admin", "embryologist"))):
    values = payload.model_dump()
    values["source_url"] = str(payload.source_url)
    if len(values["source_url"]) > 2000:
        raise HTTPException(422, "Source URL must be at most 2000 characters")
    row = LiteratureDocument(**values, organization_id=organization(user), created_by=user.username,
                             checksum=hashlib.sha256(payload.content.encode()).hexdigest())
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This document text is already in your corpus")
    db.refresh(row)
    return {"document_id": row.document_id, "title": row.title}


@router.put("/documents/{document_id}/retraction")
def mark_retraction(document_id: int, payload: Retraction, db: Session = Depends(get_db),
                    user: User = Depends(require_role("admin", "organization_admin", "embryologist"))):
    """SRS FR9.16: mark a paper retracted (with its notice), so it answers nothing, or take a wrong mark back. Audited."""
    row = db.query(LiteratureDocument).filter_by(organization_id=organization(user), document_id=document_id).first()
    if row is None:
        raise HTTPException(404, "Document not found")
    if payload.retracted_on is not None and payload.retracted_on > date.today():
        raise HTTPException(422, "The retraction date is in the future.")
    row.retracted_on, row.retraction_note = payload.retracted_on, payload.note
    row.retraction_source = str(payload.source_url)[:2000] if payload.source_url else None
    db.commit()
    return {"document_id": row.document_id, "retracted_on": row.retracted_on, "retraction_note": row.retraction_note}


@router.post("/query")
def query(payload: Question, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # SRS FR9.16: a retracted paper answers nothing; it stays on the list, marked.
    rows = db.query(LiteratureDocument).filter_by(organization_id=organization(user)).filter(
        LiteratureDocument.retracted_on.is_(None)).all()
    try:
        return answer_question(db, payload.question, rows)
    except ValueError:
        # An answer citing outside its sources, or a changed embedding model: a fixed message here, the detail in the
        # log (SEC-18, PLAN step 2.6). The text of such errors used to be the answer.
        logger.exception("Literature query failed")
        raise HTTPException(502, "The literature assistant could not give an answer it can support with its sources. "
                                 "Try again, or report it with the request id.")


@router.get("/status")
def status(user: User = Depends(get_current_user)):
    organization(user)
    config = settings()
    return {key: config[key] for key in ("enabled", "provider", "model", "embedding_model")}


@router.post("/seed", status_code=201)
def seed(db: Session = Depends(get_db), user: User = Depends(require_role("admin", "organization_admin", "embryologist"))):
    from app.services.literature_seed import seed_corpus
    return seed_corpus(db, organization(user), user.username)
