"""Corrections with their reasons (SRS FR2.46, migration 027, DEC-99): what a record said, what it says now, and why.

Read by whoever may read the record: staff, with laboratory records only for the roles that read the laboratory.
A correction of a voided record is shown only with the record (administrators, ``include_voided``).
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import LAB_READ_ROLES, get_current_user
from app.database import Base, get_db
from app.models.et_transfer import ETTransfer
from app.models.record_correction import RecordCorrection
from app.models.user import User
from app.services.corrections import RECORD_TYPES
from app.services.voiding import INCLUDE_VOIDED, voided_view

router = APIRouter()

LAB_RECORDS = {"opu_session", "ivf_batch", "ivm_batch", "embryo_observation"}


def _model(record_type: str):
    tables = {kind: table for table, kind in RECORD_TYPES.items()}
    table = tables.get(record_type)
    for mapper in Base.registry.mappers:
        if table is not None and getattr(mapper.class_, "__tablename__", None) == table:
            return mapper.class_
    raise HTTPException(422, f"Unknown record type '{record_type}'")


def correction_rows(db: Session, query) -> list[dict]:
    rows = query.order_by(RecordCorrection.corrected_at.desc(), RecordCorrection.correction_id.desc()).limit(200).all()
    names = dict(db.query(User.user_id, User.username).filter(
        User.user_id.in_({row.corrected_by_user_id for row in rows if row.corrected_by_user_id})).all()) if rows else {}
    return [{"correction_id": row.correction_id, "record_type": row.record_type, "record_id": row.record_id,
             "transfer_id": row.transfer_id, "field": row.field, "old_value": row.old_value, "new_value": row.new_value,
             "reason": row.reason, "corrected_by": names.get(row.corrected_by_user_id),
             "corrected_at": row.corrected_at} for row in rows]


@router.get("/")
def list_corrections(
    transfer_id: Optional[int] = Query(None, description="Every correction of a case: the transfer, its checks, "
                                                         "calving, treatments and predictions"),
    record_type: Optional[str] = Query(None, description="With record_id: one record, e.g. pregnancy_check"),
    record_id: Optional[int] = None,
    include_voided: bool = INCLUDE_VOIDED,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """The corrections of a case or of one record, newest first, with the old and new values and the reason."""
    org = current_user.organization_id
    options = voided_view(current_user, include_voided)
    lab_reader = current_user.role in LAB_READ_ROLES
    if record_type in LAB_RECORDS and not lab_reader:
        raise HTTPException(403, "Laboratory records are read by the laboratory roles")
    query = db.query(RecordCorrection).filter(RecordCorrection.organization_id == org)
    if transfer_id is not None:
        if not db.query(ETTransfer).execution_options(**options).filter(
                ETTransfer.transfer_id == transfer_id, ETTransfer.organization_id == org).first():
            raise HTTPException(404, "Case not found")
        query = query.filter(RecordCorrection.transfer_id == transfer_id)
    elif record_type is not None and record_id is not None:
        model = _model(record_type)
        key = model.__table__.primary_key.columns.values()[0]
        if not db.query(model).execution_options(**options).filter(key == record_id,
                                                                   model.organization_id == org).first():
            raise HTTPException(404, "Record not found")
        query = query.filter(RecordCorrection.record_type == record_type, RecordCorrection.record_id == record_id)
    else:
        raise HTTPException(422, "Name a case (transfer_id) or a record (record_type and record_id)")
    if not lab_reader:
        query = query.filter(RecordCorrection.record_type.notin_(LAB_RECORDS))
    return {"items": correction_rows(db, query)}
