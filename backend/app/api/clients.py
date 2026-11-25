"""Clients (migration 023, SRS FR2.51). Every query filters the caller's organization: the mixin does not.

Contact details are personal data (DATA_PROTECTION.md): administrators read and change them; other staff see the
name, notes and counts. Clients are created and changed by administrators. A client's transfers are linked from the
transfer (``et_transfers.client_id``).
"""
import math
from collections import defaultdict
from typing import Optional

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.client import Client
from app.models.et_transfer import ETTransfer
from app.models.laboratory import Laboratory
from app.models.user import User
from app.schemas.client import ClientCreate, ClientResponse, ClientUpdate, ResearchConsent
from app.schemas.common import PaginatedResponse
from app.services.update_rules import checked_changes
from app.services.versions import EXPECTED_VERSION, check_version

router = APIRouter()
CONTACT = ("contact_name", "contact_phone", "contact_email")


def _answers(db: Session, clients: list[Client], user: User) -> list[dict]:
    ids = [c.client_id for c in clients]
    transfers, farms = {}, defaultdict(list)
    if ids:
        transfers = dict(db.query(ETTransfer.client_id, func.count(ETTransfer.transfer_id))
                         .filter(ETTransfer.organization_id == user.organization_id, ETTransfer.client_id.in_(ids))
                         .group_by(ETTransfer.client_id).all())
        for client_id, name in (db.query(Laboratory.client_id, Laboratory.name)
                                .filter(Laboratory.organization_id == user.organization_id,
                                        Laboratory.client_id.in_(ids)).order_by(Laboratory.name)):
            farms[client_id].append(name)
    admin = user.role in ADMIN_ROLES
    answers = []
    for c in clients:
        d = {col.name: getattr(c, col.name) for col in c.__table__.columns}
        if not admin:
            d.update({field: None for field in CONTACT})
        d["transfers"] = transfers.get(c.client_id, 0)
        d["farms"] = farms[c.client_id]
        answers.append(d)
    return answers


def _owned(db: Session, client_id: int, user: User) -> Client:
    client = db.query(Client).filter(Client.client_id == client_id,
                                     Client.organization_id == user.organization_id).first()
    if client is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found in your organization")
    return client


def _code_free(db: Session, code: Optional[str], user: User, client_id: Optional[int] = None) -> None:
    if not code:
        return
    q = db.query(Client.client_id).filter(Client.organization_id == user.organization_id, Client.code == code)
    if client_id is not None:
        q = q.filter(Client.client_id != client_id)
    if q.first():
        raise HTTPException(status.HTTP_409_CONFLICT, f"Another client already has the code {code}")


@router.get("/", response_model=PaginatedResponse[ClientResponse])
def list_clients(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(25, ge=1, le=100),
    search: Optional[str] = Query(None, max_length=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Client).filter(Client.organization_id == current_user.organization_id)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(Client.name.ilike(like) | Client.code.ilike(like) | Client.also_recorded_as.ilike(like))
    total = q.count()
    rows = q.order_by(Client.name, Client.client_id).offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(items=_answers(db, rows, current_user), total=total, page=page, page_size=page_size,
                             pages=math.ceil(total / page_size) if total else 0)


@router.get("/{client_id}", response_model=ClientResponse)
def get_client(client_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _answers(db, [_owned(db, client_id, current_user)], current_user)[0]


@router.post("/", response_model=ClientResponse, status_code=status.HTTP_201_CREATED)
def create_client(payload: ClientCreate, db: Session = Depends(get_db),
                  current_user: User = Depends(require_role(*ADMIN_ROLES))):
    _code_free(db, payload.code, current_user)
    client = Client(**payload.model_dump(), organization_id=current_user.organization_id)
    db.add(client)
    db.commit()
    db.refresh(client)
    return _answers(db, [client], current_user)[0]


@router.post("/{client_id}/research-consent", response_model=ClientResponse)
def record_research_consent(client_id: int, payload: ResearchConsent, version: int | None = EXPECTED_VERSION,
                            db: Session = Depends(get_db),
                            current_user: User = Depends(require_role(*ADMIN_ROLES))):
    """SRS FR10.13: record that the client consented to research use (with the date), or withdrew it. Only then do
    their transfers go into an anonymised research export; audited."""
    client = _owned(db, client_id, current_user)
    check_version(db, client, version)
    if payload.given and payload.consent_on is None:
        raise HTTPException(422, "Give the date the client consented (SRS FR10.13).")
    if payload.consent_on and payload.consent_on > date.today():
        raise HTTPException(422, "The consent date cannot be in the future.")
    client.research_consent = payload.given
    client.research_consent_on = payload.consent_on if payload.given else None
    client.research_consent_note = (payload.note or "").strip() or None
    client.research_consent_by_user_id = current_user.user_id
    db.commit()
    db.refresh(client)
    return _answers(db, [client], current_user)[0]


@router.put("/{client_id}", response_model=ClientResponse)
def update_client(client_id: int, payload: ClientUpdate, version: int | None = EXPECTED_VERSION, db: Session = Depends(get_db),
                  current_user: User = Depends(require_role(*ADMIN_ROLES))):
    client = _owned(db, client_id, current_user)
    check_version(db, client, version)
    changes = checked_changes(client, payload, ClientCreate)
    if "code" in changes:
        _code_free(db, changes["code"], current_user, client_id)
    for field, value in changes.items():
        setattr(client, field, value)
    db.commit()
    db.refresh(client)
    return _answers(db, [client], current_user)[0]
