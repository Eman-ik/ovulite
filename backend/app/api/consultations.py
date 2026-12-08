"""Consultation requests (SRS FR1.25, UC-26; migration 030, DEC-102).

An approved viewer, a prospective client, sends a request with a short message and sees its status; administrators see
the requests and mark them handled. Handling a request changes no other record. Audited (FR10.3).

Since DEC-170 (the owner, 8 December) an administrator may delete a request or a visitor's question for good, after the
screen asks. The audit trail keeps who deleted which message and when, never its text or the sender's details.
"""
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, require_role
from app.database import get_db
from app.schemas.rules import Written
from app.models.consultation import ConsultationRequest
from app.models.public_inquiry import PublicInquiry
from app.models.user import User

router = APIRouter()


class ConsultationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    message: Written = Field(min_length=3, max_length=2000)


class ConsultationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["Open", "Handled"]


class ConsultationResponse(BaseModel):
    request_id: int
    message: str
    status: str
    created_at: datetime
    handled_at: Optional[datetime] = None
    # For administrators: who asked, and how to reach them.
    requester: Optional[str] = None
    requester_name: Optional[str] = None
    requester_email: Optional[str] = None
    requester_phone: Optional[str] = None
    requester_business: Optional[str] = None


def _response(row: ConsultationRequest, requester: Optional[User] = None) -> ConsultationResponse:
    who = {}
    if requester is not None:
        who = {"requester": requester.username, "requester_name": requester.full_name,
               "requester_email": requester.email, "requester_phone": requester.phone,
               "requester_business": requester.business_name}
    return ConsultationResponse(request_id=row.request_id, message=row.message, status=row.status,
                                created_at=row.created_at, handled_at=row.handled_at, **who)


@router.post("/", response_model=ConsultationResponse, status_code=status.HTTP_201_CREATED)
def request_consultation(payload: ConsultationCreate, db: Session = Depends(get_db),
                         current_user: User = Depends(require_role("viewer"))) -> ConsultationResponse:
    """A prospective client asks for a consultation; an administrator sees it in the application."""
    message = payload.message.strip()
    if len(message) < 3:
        raise HTTPException(422, "Write a short message: what you would like to discuss.")
    row = ConsultationRequest(organization_id=current_user.organization_id, requester_user_id=current_user.user_id,
                              message=message)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _response(row)


@router.get("/mine", response_model=list[ConsultationResponse])
def my_consultations(db: Session = Depends(get_db),
                     current_user: User = Depends(require_role("viewer"))) -> list[ConsultationResponse]:
    """The viewer's own requests, newest first, with their status."""
    rows = (db.query(ConsultationRequest).filter(ConsultationRequest.requester_user_id == current_user.user_id)
            .order_by(ConsultationRequest.created_at.desc(), ConsultationRequest.request_id.desc()).all())
    return [_response(r) for r in rows]


@router.get("/", response_model=list[ConsultationResponse])
def list_consultations(status_filter: Optional[Literal["Open", "Handled"]] = Query(None, alias="status"),
                       db: Session = Depends(get_db),
                       current_user: User = Depends(require_role(*ADMIN_ROLES))) -> list[ConsultationResponse]:
    """Every request in the organization, open ones first, with who asked and how to reach them."""
    query = (db.query(ConsultationRequest, User).join(User, User.user_id == ConsultationRequest.requester_user_id)
             .filter(ConsultationRequest.organization_id == current_user.organization_id))
    if status_filter:
        query = query.filter(ConsultationRequest.status == status_filter)
    rows = query.order_by((ConsultationRequest.status == "Handled"), ConsultationRequest.created_at.desc()).all()
    return [_response(row, requester) for row, requester in rows]


@router.patch("/{request_id}", response_model=ConsultationResponse)
def handle_consultation(request_id: int, payload: ConsultationUpdate, db: Session = Depends(get_db),
                        current_user: User = Depends(require_role(*ADMIN_ROLES))) -> ConsultationResponse:
    """Mark a request handled (or open again). Nothing else changes."""
    row = db.query(ConsultationRequest).filter(ConsultationRequest.request_id == request_id,
                                               ConsultationRequest.organization_id == current_user.organization_id).first()
    if row is None:
        raise HTTPException(404, "Consultation request not found")
    row.status = payload.status
    row.handled_by_user_id = current_user.user_id if payload.status == "Handled" else None
    row.handled_at = datetime.now(timezone.utc) if payload.status == "Handled" else None
    db.commit()
    db.refresh(row)
    return _response(row, db.get(User, row.requester_user_id))


@router.delete("/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_consultation(request_id: int, db: Session = Depends(get_db),
                        current_user: User = Depends(require_role(*ADMIN_ROLES))) -> None:
    """Delete a request for good (DEC-170); it leaves the requester's own list too. Nothing else changes."""
    row = db.query(ConsultationRequest).filter(ConsultationRequest.request_id == request_id,
                                               ConsultationRequest.organization_id == current_user.organization_id).first()
    if row is None:
        raise HTTPException(404, "Consultation request not found")
    db.delete(row)
    db.commit()


# ── Visitors' questions from the public page (migration 055, DEC-150) ──

class InquiryResponse(BaseModel):
    inquiry_id: int
    name: str
    email: str
    phone: str
    message: str
    status: str
    created_at: datetime
    handled_at: Optional[datetime] = None
    handled_by: Optional[str] = None


def _inquiry(db: Session, row: PublicInquiry) -> InquiryResponse:
    handler = db.get(User, row.handled_by_user_id) if row.handled_by_user_id else None
    return InquiryResponse(inquiry_id=row.inquiry_id, name=row.name, email=row.email, phone=row.phone, message=row.message,
                           status=row.status, created_at=row.created_at, handled_at=row.handled_at,
                           handled_by=(handler.full_name or handler.username) if handler else None)


@router.get("/inquiries", response_model=list[InquiryResponse])
def list_inquiries(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ADMIN_ROLES))) -> list[InquiryResponse]:
    """Every visitor's question, the new ones first."""
    rows = (db.query(PublicInquiry).filter(PublicInquiry.organization_id == current_user.organization_id)
            .order_by((PublicInquiry.status == "Handled"), PublicInquiry.created_at.desc(), PublicInquiry.inquiry_id.desc()).limit(500).all())
    return [_inquiry(db, r) for r in rows]


@router.patch("/inquiries/{inquiry_id}", response_model=InquiryResponse)
def handle_inquiry(inquiry_id: int, payload: ConsultationUpdate, db: Session = Depends(get_db),
                   current_user: User = Depends(require_role(*ADMIN_ROLES))) -> InquiryResponse:
    """Mark a visitor's question handled (or open again). Nothing else changes."""
    row = db.query(PublicInquiry).filter(PublicInquiry.inquiry_id == inquiry_id,
                                         PublicInquiry.organization_id == current_user.organization_id).first()
    if row is None:
        raise HTTPException(404, "Message not found")
    row.status = payload.status
    row.handled_by_user_id = current_user.user_id if payload.status == "Handled" else None
    row.handled_at = datetime.now(timezone.utc) if payload.status == "Handled" else None
    db.commit()
    db.refresh(row)
    return _inquiry(db, row)


@router.delete("/inquiries/{inquiry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_inquiry(inquiry_id: int, db: Session = Depends(get_db),
                   current_user: User = Depends(require_role(*ADMIN_ROLES))) -> None:
    """Delete a visitor's question for good (DEC-170). Nothing else changes."""
    row = db.query(PublicInquiry).filter(PublicInquiry.inquiry_id == inquiry_id,
                                         PublicInquiry.organization_id == current_user.organization_id).first()
    if row is None:
        raise HTTPException(404, "Message not found")
    db.delete(row)
    db.commit()
