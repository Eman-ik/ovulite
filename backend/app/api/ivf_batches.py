"""CRUD API endpoints for IVF Batches."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import LAB_WRITE_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.embryo import Embryo
from app.models.ivf_batch import IVFBatch
from app.models.ivm_batch import IVMBatch
from app.models.opu_session import OPUSession
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.services import lab_chain, lab_fit, order_spine
from app.schemas.ivf_batch import IVFBatchBase, IVFBatchCreate, IVFBatchResponse, IVFBatchUpdate
from app.services.record_issues import broken_rules
from app.services.corrections import CORRECTION_REASON, note_corrections
from app.services.update_rules import checked_changes
from app.services.versions import EXPECTED_VERSION, check_version
from app.services.voiding import VOID_REASON, refuse_while_used, void

from app.services import controlled_lists

router = APIRouter()


def _build_detail(b: IVFBatch) -> dict:
    d = {c.name: getattr(b, c.name) for c in b.__table__.columns}
    # The donor's tag, or for a pooled session every tag and "(pooled)" (DEC-94).
    d["opu_donor_tag"] = b.opu_session.donor_label if b.opu_session else None
    d["opu_date"] = b.opu_session.opu_date if b.opu_session else None
    d["sire_name"] = b.sire.name if b.sire else None
    d["embryologist_name"] = b.embryologist.name if b.embryologist else None
    d["order_label"] = order_spine.order_label(b)
    d["order_id"] = b.order_line.order_id if b.order_line else None
    d["data_issues"] = broken_rules(IVFBatchBase, d)  # FR2.49, REL-10
    return d


def _with_joins(db: Session):
    return db.query(IVFBatch).options(
        joinedload(IVFBatch.opu_session).joinedload(OPUSession.donor),
        joinedload(IVFBatch.opu_session).selectinload(OPUSession.donor_links),
        joinedload(IVFBatch.sire),
        joinedload(IVFBatch.embryologist),
    )


@router.get("/", response_model=PaginatedResponse[IVFBatchResponse])
def list_ivf_batches(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(25, ge=1, le=100),
    opu_id: Optional[int] = None,
    sire_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List IVF batches with pagination, optionally filtered by OPU session or sire."""
    q = _with_joins(db).filter(IVFBatch.organization_id == current_user.organization_id)
    if opu_id is not None:
        q = q.filter(IVFBatch.opu_id == opu_id)
    if sire_id is not None:
        q = q.filter(IVFBatch.sire_id == sire_id)
    total = q.count()
    items = q.order_by(IVFBatch.ivf_batch_id).offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=[_build_detail(b) for b in items], total=total, page=page, page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{ivf_batch_id}", response_model=IVFBatchResponse)
def get_ivf_batch(ivf_batch_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    b = _with_joins(db).filter(
        IVFBatch.ivf_batch_id == ivf_batch_id, IVFBatch.organization_id == current_user.organization_id
    ).first()
    if not b:
        raise HTTPException(status_code=404, detail="IVF batch not found")
    return _build_detail(b)


def _check_ivm_stage(db: Session, organization_id: int, opu_id: Optional[int], ivm_batch_id: Optional[int]) -> None:
    """SRS BR3.5: the lab sequence is OPU -> IVM -> IVF, so an IVF batch comes from an IVM batch of its own OPU
    session. A missing IVM batch is refused by the caller where it is required (a new batch)."""
    if ivm_batch_id is None:
        return
    # Another organization's record and a missing one get the same answer, in the tenancy check's words
    # (app/services/tenancy.py), so the error says nothing about the other organization.
    opu = db.query(OPUSession.opu_id).filter(
        OPUSession.opu_id == opu_id, OPUSession.organization_id == organization_id
    ).first()
    if opu is None:
        raise HTTPException(422, "opu_id does not identify a record in your organization")
    ivm = db.query(IVMBatch).filter(
        IVMBatch.ivm_batch_id == ivm_batch_id, IVMBatch.organization_id == organization_id
    ).first()
    if ivm is None:
        raise HTTPException(422, "ivm_batch_id does not identify a record in your organization")
    if ivm.opu_id != opu_id:
        raise HTTPException(422, "The IVM batch does not belong to this OPU session.")


@router.post("/", response_model=IVFBatchResponse, status_code=status.HTTP_201_CREATED)
def create_ivf_batch(
    payload: IVFBatchCreate, confirm_mismatch: bool = False,  # DEC-206: another sire, or a sire of another breed
    db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    if payload.ivm_batch_id is None:
        raise HTTPException(422, "Record the IVM batch for this OPU session before creating the IVF batch.")
    _check_ivm_stage(db, current_user.organization_id, payload.opu_id, payload.ivm_batch_id)
    values = controlled_lists.check_values(db, current_user.organization_id, "ivf", payload.model_dump())  # FR2.12
    lab_chain.check_ivf(db, None, values, current_user.organization_id)  # FR3.13: fits its OPU and IVM
    if values.get("order_line_id") is None:  # DEC-172: the OPU session's order line, when the batch names none
        values["order_line_id"] = order_spine.line_of_session(db, values["opu_id"], current_user.organization_id)
    order_spine.check_lab_link(db, current_user.organization_id, values["order_line_id"], "an IVF batch")
    lab_fit.ask(lab_fit.batch_notes(db, current_user.organization_id, values["order_line_id"], values.get("sire_id")),
                confirm_mismatch)
    b = IVFBatch(**values, organization_id=current_user.organization_id)
    db.add(b)
    db.commit()
    db.refresh(b)
    return _build_detail(b)


@router.put("/{ivf_batch_id}", response_model=IVFBatchResponse)
def update_ivf_batch(
    ivf_batch_id: int, payload: IVFBatchUpdate, reason: Optional[str] = CORRECTION_REASON, version: int | None = EXPECTED_VERSION,
    confirm_mismatch: bool = False,  # DEC-206
    db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    """Edit an IVF batch. Changing its recorded date, OPU session, IVM batch or sire needs `reason` (SRS FR2.46)."""
    b = db.query(IVFBatch).filter(
        IVFBatch.ivf_batch_id == ivf_batch_id, IVFBatch.organization_id == current_user.organization_id
    ).first()
    if not b:
        raise HTTPException(status_code=404, detail="IVF batch not found")
    check_version(db, b, version)
    changes = controlled_lists.check_values(db, current_user.organization_id, "ivf",
                                            checked_changes(b, payload, IVFBatchCreate), b)  # FR2.12
    # Older batches without an IVM batch stay editable; a change of OPU session or IVM batch must still match.
    if "opu_id" in changes or "ivm_batch_id" in changes:
        _check_ivm_stage(db, current_user.organization_id, changes.get("opu_id", b.opu_id),
                         changes.get("ivm_batch_id", b.ivm_batch_id))
    # FR3.13: still fits its OPU session and IVM batch, and its embryos; they follow a corrected sire or session.
    lab_chain.check_ivf(db, b, changes, current_user.organization_id)
    if changes.get("order_line_id") not in (None, b.order_line_id):
        order_spine.check_lab_link(db, current_user.organization_id, changes["order_line_id"], "an IVF batch")
    if {"sire_id", "order_line_id"} & changes.keys():  # DEC-206: only what the edit touches
        lab_fit.ask(lab_fit.batch_notes(db, current_user.organization_id, changes.get("order_line_id", b.order_line_id),
                                        changes.get("sire_id", b.sire_id)), confirm_mismatch)
    before = {"sire_id": b.sire_id, "opu_id": b.opu_id}
    note_corrections(db, b, changes, reason, current_user)
    for key, value in changes.items():
        setattr(b, key, value)
    lab_chain.follow_ivf(db, b, before, reason, current_user)
    db.commit()
    db.refresh(b)
    return _build_detail(b)


@router.delete("/{ivf_batch_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ivf_batch(ivf_batch_id: int, reason: str = VOID_REASON, db: Session = Depends(get_db),
                     current_user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    """Void an IVF batch entered in error (SRS FR2.47): kept, left out of every count."""
    b = db.query(IVFBatch).filter(
        IVFBatch.ivf_batch_id == ivf_batch_id, IVFBatch.organization_id == current_user.organization_id
    ).first()
    if not b:
        raise HTTPException(status_code=404, detail="IVF batch not found")
    refuse_while_used(db.query(Embryo).filter(Embryo.ivf_batch_id == ivf_batch_id,
                                              Embryo.organization_id == current_user.organization_id).count(),
                      "embryo(s)")
    void(b, current_user, reason)
    db.commit()
