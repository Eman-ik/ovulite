"""Consultation requests (SRS FR1.25, UC-26; migration 030, DEC-102).

An approved viewer, a prospective client, sends a request with a short message and sees its status; administrators see
the requests and mark them handled. Handling a request changes no other record. Audited (FR10.3).

Since DEC-171 (the owner, 10 December) a visitor's message is a lead: an administrator makes a client from it or deletes it.
Consultation requests have no screen any more (only leads are taken); their routes stay for the records already kept.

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
from app.models.client import Client
from app.models.consultation import ConsultationRequest
from app.models.laboratory import Laboratory
from app.models.public_inquiry import PublicInquiry
from app.models.user import User
from app.schemas.client import ClientCreate
from app.services import farms, lead_matches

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
    farm: Optional[str] = None
    city: Optional[str] = None
    animals: Optional[str] = None
    animal_count: Optional[int] = None
    breed: Optional[str] = None
    service: Optional[str] = None
    pregnancies_wanted: Optional[int] = None
    status: str  # New, Contacted, Client, Declined (DEC-183)
    decline_reason: Optional[str] = None
    created_at: datetime
    handled_at: Optional[datetime] = None  # when its state was last set, and by whom
    handled_by: Optional[str] = None
    # The client an administrator made from this lead (DEC-171).
    client_id: Optional[int] = None
    client_code: Optional[str] = None
    # Who it may already be (DEC-183): clients and other leads with the same phone, email or farm.
    same_as: list[str] = []
    may_be_client: bool = False
    client_matches: list[int] = []  # DEC-206: the clients it may be, offered first when it is linked to one


class InquiryUpdate(BaseModel):
    """A lead's state set by an administrator (DEC-183): Client is set only by Make client."""
    model_config = ConfigDict(extra="forbid")
    status: Literal["New", "Contacted", "Declined"]
    decline_reason: Optional[Written] = Field(None, min_length=3, max_length=500)
    # The state the screen showed: refused if the lead has changed since (another administrator), so an old screen never
    # undoes a newer state. It also makes each change its own submission for the client's Idempotency-Key.
    from_status: Optional[Literal["New", "Contacted", "Client", "Declined"]] = None


def _inquiry(db: Session, row: PublicInquiry, match: Optional[dict] = None) -> InquiryResponse:
    handler = db.get(User, row.handled_by_user_id) if row.handled_by_user_id else None
    made = db.get(Client, row.client_id) if row.client_id else None
    match = match if match is not None else lead_matches.matches(db, row.organization_id, [row])[row.inquiry_id]
    return InquiryResponse(inquiry_id=row.inquiry_id, name=row.name, email=row.email, phone=row.phone, message=row.message,
                           farm=row.farm, city=row.city, animals=row.animals, animal_count=row.animal_count, breed=row.breed,
                           service=row.service, pregnancies_wanted=row.pregnancies_wanted,
                           status=row.status, decline_reason=row.decline_reason, created_at=row.created_at,
                           handled_at=row.handled_at, handled_by=(handler.full_name or handler.username) if handler else None,
                           client_id=row.client_id, client_code=made.code if made else None,
                           same_as=match["same_as"], may_be_client=bool(match["client_ids"]),
                           client_matches=match["client_ids"])


class LeadToClient(ClientCreate):
    """The client an administrator makes from a lead: the client form's fields, and the farm to register with it."""
    farm: Optional[str] = Field(None, max_length=120)


class LeadMadeClient(BaseModel):
    client_id: int
    code: str
    farm: Optional[str] = None
    farm_note: Optional[str] = None
    lead: InquiryResponse


@router.get("/inquiries", response_model=list[InquiryResponse])
def list_inquiries(db: Session = Depends(get_db), current_user: User = Depends(require_role(*ADMIN_ROLES))) -> list[InquiryResponse]:
    """Every visitor's question, the new ones first, each with who it may already be (DEC-183)."""
    rows = (db.query(PublicInquiry).filter(PublicInquiry.organization_id == current_user.organization_id)
            .order_by((PublicInquiry.status != "New"), PublicInquiry.created_at.desc(), PublicInquiry.inquiry_id.desc()).limit(500).all())
    found = lead_matches.matches(db, current_user.organization_id, rows)
    return [_inquiry(db, r, found[r.inquiry_id]) for r in rows]


@router.patch("/inquiries/{inquiry_id}", response_model=InquiryResponse)
def handle_inquiry(inquiry_id: int, payload: InquiryUpdate, db: Session = Depends(get_db),
                   current_user: User = Depends(require_role(*ADMIN_ROLES))) -> InquiryResponse:
    """Set a lead's state (DEC-183): New, Contacted, or Declined with its reason. A lead made a client stays one."""
    row = db.query(PublicInquiry).filter(PublicInquiry.inquiry_id == inquiry_id,
                                         PublicInquiry.organization_id == current_user.organization_id).first()
    if row is None:
        raise HTTPException(404, "Message not found")
    if row.status == "Client":
        made = db.get(Client, row.client_id) if row.client_id else None
        raise HTTPException(409, f"This lead is the client {made.code if made else row.client_id}; its state stays Client.")
    if payload.from_status is not None and payload.from_status != row.status:
        raise HTTPException(409, f"This lead is {row.status} now, not {payload.from_status}: someone changed it. Open Messages again.")
    if payload.status == "Declined" and not payload.decline_reason:
        raise HTTPException(422, "Give the reason the lead is declined")
    if payload.status != "Declined" and payload.decline_reason:
        raise HTTPException(422, "A reason is given only when the lead is declined")
    row.status = payload.status
    row.decline_reason = payload.decline_reason if payload.status == "Declined" else None
    row.handled_by_user_id = current_user.user_id
    row.handled_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return _inquiry(db, row)


@router.post("/inquiries/{inquiry_id}/client", response_model=LeadMadeClient, status_code=status.HTTP_201_CREATED)
def make_client(inquiry_id: int, payload: LeadToClient, confirm_duplicate: bool = Query(False),
                db: Session = Depends(get_db), current_user: User = Depends(require_role(*ADMIN_ROLES))) -> LeadMadeClient:
    """Make a client from a visitor's lead (owner, 10 December; DEC-171). The client takes its code (CL-n) from the server;
    the farm named is registered as a farm of that client, or an existing farm with no client is linked to it (a farm of
    another client is left as it is, and the answer says so). The lead's state becomes Client and it keeps the client it
    gave. A lead that may already be a client (DEC-183) is refused unless `confirm_duplicate`."""
    row = db.query(PublicInquiry).filter(PublicInquiry.inquiry_id == inquiry_id,
                                         PublicInquiry.organization_id == current_user.organization_id).first()
    if row is None:
        raise HTTPException(404, "Message not found")
    if row.client_id is not None:
        made = db.get(Client, row.client_id)
        raise HTTPException(409, f"This lead is already the client {made.code if made else row.client_id}.")
    if row.status == "Declined":
        raise HTTPException(409, "This lead was declined: set it Contacted first to make it a client")
    org_id = current_user.organization_id
    same = lead_matches.matches(db, org_id, [row])[row.inquiry_id]
    if same["client_ids"] and not confirm_duplicate:  # DEC-183: never a second client unnoticed
        said = "; ".join(x for x in same["same_as"] if x.startswith("Client "))
        raise HTTPException(409, {"code": "possible_duplicate", "message": f"This lead may already be a client: {said}. "
                                  "Confirm to make a new client anyway."})
    client = Client(**payload.model_dump(exclude={"farm"}), organization_id=org_id)
    db.add(client)
    db.flush()
    farm_name, note = (payload.farm or "").strip() or None, None
    if farm_name:
        site = farms.find(db, org_id, farm_name)
        if site is None:
            db.add(Laboratory(organization_id=org_id, name=farm_name, site_type="Farm", is_farm=True, client_id=client.client_id,
                              city=row.city))
        elif site.client_id is None:
            site.client_id, site.is_farm = client.client_id, True
            farm_name = site.name
        else:
            other = db.get(Client, site.client_id)
            note = f"The farm {site.name} belongs to {other.name if other else 'another client'} and was left as it is."
            farm_name = None
    row.client_id = client.client_id
    row.status, row.handled_by_user_id, row.handled_at = "Client", current_user.user_id, datetime.now(timezone.utc)
    db.commit()
    db.refresh(client)
    db.refresh(row)
    return LeadMadeClient(client_id=client.client_id, code=client.code, farm=farm_name, farm_note=note, lead=_inquiry(db, row))


class LeadLink(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    client_id: int


@router.post("/inquiries/{inquiry_id}/link-client", response_model=LeadMadeClient)
def link_client(inquiry_id: int, payload: LeadLink, db: Session = Depends(get_db),
                current_user: User = Depends(require_role(*ADMIN_ROLES))) -> LeadMadeClient:
    """A lead from a client already registered (the review's #13, DEC-206): the lead becomes that client's, as Make client
    would leave it, and no second client is made. Its farm is not registered: the client's farms are as they were."""
    row = db.query(PublicInquiry).filter(PublicInquiry.inquiry_id == inquiry_id,
                                         PublicInquiry.organization_id == current_user.organization_id).first()
    if row is None:
        raise HTTPException(404, "Message not found")
    if row.client_id is not None:
        made = db.get(Client, row.client_id)
        raise HTTPException(409, f"This lead is already the client {made.code if made else row.client_id}.")
    if row.status == "Declined":
        raise HTTPException(409, "This lead was declined: set it Contacted first to link it to a client")
    client = db.query(Client).filter(Client.client_id == payload.client_id,
                                     Client.organization_id == current_user.organization_id).first()
    if client is None:
        raise HTTPException(422, "client_id does not identify a client in your organization")
    row.client_id = client.client_id
    row.status, row.handled_by_user_id, row.handled_at = "Client", current_user.user_id, datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return LeadMadeClient(client_id=client.client_id, code=client.code, lead=_inquiry(db, row))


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
