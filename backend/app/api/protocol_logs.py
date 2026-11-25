"""CRUD API endpoints for Protocol Logs (synchronization protocol steps)."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import ET_WRITE_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.protocol_log import ProtocolLog
from app.models.synchronization_enrollment import SynchronizationEnrollment
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.protocol_log import ProtocolLogCreate, ProtocolLogResponse, ProtocolLogUpdate
from app.services.corrections import CORRECTION_REASON, note_corrections
from app.services.update_rules import checked_changes
from app.services.versions import EXPECTED_VERSION, check_version
from app.services.voiding import VOID_REASON, void

router = APIRouter()


@router.get("/", response_model=PaginatedResponse[ProtocolLogResponse])
def list_protocol_logs(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(25, ge=1, le=100),
    transfer_id: Optional[int] = None,
    protocol_id: Optional[int] = None,
    recipient_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List protocol log entries, optionally filtered by transfer, protocol or the recipient treated."""
    q = db.query(ProtocolLog).filter(ProtocolLog.organization_id == current_user.organization_id)
    if transfer_id is not None:
        q = q.filter(ProtocolLog.transfer_id == transfer_id)
    if protocol_id is not None:
        q = q.filter(ProtocolLog.protocol_id == protocol_id)
    if recipient_id is not None:
        hers = db.query(SynchronizationEnrollment.enrollment_id).filter(
            SynchronizationEnrollment.organization_id == current_user.organization_id, SynchronizationEnrollment.recipient_id == recipient_id)
        q = q.filter(ProtocolLog.enrollment_id.in_(hers))
    total = q.count()
    items = q.order_by(ProtocolLog.log_id).offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=items, total=total, page=page, page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{log_id}", response_model=ProtocolLogResponse)
def get_protocol_log(log_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    log = db.query(ProtocolLog).filter(
        ProtocolLog.log_id == log_id, ProtocolLog.organization_id == current_user.organization_id
    ).first()
    if not log:
        raise HTTPException(status_code=404, detail="Protocol log entry not found")
    return log


@router.post("/", response_model=ProtocolLogResponse, status_code=status.HTTP_201_CREATED)
def create_protocol_log(
    payload: ProtocolLogCreate, db: Session = Depends(get_db), current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    log = ProtocolLog(**payload.model_dump(), organization_id=current_user.organization_id)
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


@router.put("/{log_id}", response_model=ProtocolLogResponse)
def update_protocol_log(
    log_id: int, payload: ProtocolLogUpdate, reason: Optional[str] = CORRECTION_REASON, version: int | None = EXPECTED_VERSION, db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    """Edit a treatment log. Changing its recorded date, transfer or enrollment needs `reason` (SRS FR2.46)."""
    log = db.query(ProtocolLog).filter(
        ProtocolLog.log_id == log_id, ProtocolLog.organization_id == current_user.organization_id
    ).first()
    if not log:
        raise HTTPException(status_code=404, detail="Protocol log entry not found")
    check_version(db, log, version)
    changes = checked_changes(log, payload, ProtocolLogCreate)
    note_corrections(db, log, changes, reason, current_user)
    for key, value in changes.items():
        setattr(log, key, value)
    db.commit()
    db.refresh(log)
    return log


@router.delete("/{log_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_protocol_log(log_id: int, reason: str = VOID_REASON, db: Session = Depends(get_db),
                        current_user: User = Depends(require_role(*ET_WRITE_ROLES))):
    """Void a treatment logged in error (SRS FR2.47): kept, left out of every count."""
    log = db.query(ProtocolLog).filter(
        ProtocolLog.log_id == log_id, ProtocolLog.organization_id == current_user.organization_id
    ).first()
    if not log:
        raise HTTPException(status_code=404, detail="Protocol log entry not found")
    void(log, current_user, reason)
    db.commit()
