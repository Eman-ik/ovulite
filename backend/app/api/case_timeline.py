"""Source-backed case chronology, independent of prediction and QC modules."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.intake_batch import IntakeBatch, TransferProvenance
from app.models.user import User
from app.models.case_metadata import CaseMetadata, CaseAudit
from app.models.record_correction import RecordCorrection
from app.services.corrections import correction_rows
from app.services import case_history

router = APIRouter()


@router.get("/{transfer_id}/timeline")
def timeline(transfer_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    org_id = user.organization_id
    if org_id is None:
        raise HTTPException(403, "An organization is required")
    transfer = db.query(ETTransfer).filter_by(transfer_id=transfer_id, organization_id=org_id).first()
    if transfer is None:
        raise HTTPException(404, "Case not found")
    # The case's history from its records (SRS FR2.5, DEC-107 step 5): app/services/case_history.py.
    metadata = db.query(CaseMetadata).filter_by(transfer_id=transfer_id, organization_id=org_id).first()
    events = case_history.events(db, transfer, org_id, metadata)
    embryo = transfer.embryo if transfer.embryo and transfer.embryo.organization_id == org_id else None
    donor_id = embryo.donor_id if embryo else None

    prior = db.query(ETTransfer).filter(ETTransfer.organization_id == org_id,
                                        ETTransfer.et_date < transfer.et_date, ETTransfer.transfer_id != transfer_id)

    def history(query):
        total = query.count()
        return {"total": total, "items": [{"transfer_id": row.transfer_id, "et_number": row.et_number, "date": row.et_date,
                                           "outcome": row.pc1_result, "checkpoint_date": row.pc1_date} for row in query.order_by(ETTransfer.et_date.desc(), ETTransfer.transfer_id.desc()).limit(100)]}

    provenance = db.query(TransferProvenance).filter_by(transfer_id=transfer_id, organization_id=org_id).first()
    source = None
    if provenance:
        imported = db.query(IntakeBatch).filter_by(batch_id=provenance.batch_id, organization_id=org_id).first()
        if imported:
            source = {"source_type": provenance.source_type, "source_row": provenance.source_row,
                      "filename": imported.filename, "reference": imported.source_reference,
                      "checksum": imported.checksum, "imported_by": imported.created_by}
    if source is None and metadata:
        source = {"source_type": metadata.source_type, "reference": metadata.source_reference,
                  "imported_by": metadata.updated_by, "filename": "Manual record", "source_row": None, "checksum": None}
    audit = db.query(CaseAudit).filter_by(transfer_id=transfer_id, organization_id=org_id).order_by(CaseAudit.created_at.desc(), CaseAudit.audit_id.desc()).limit(100).all()
    return {"events": events, "review_flags": case_history.flags(db, transfer_id, org_id), "provenance": source,
            "canonical_record": metadata.data if metadata else None, "record_version": metadata.version if metadata else None,
            "audit": [{"action": row.action, "actor": row.actor, "timestamp": row.created_at, "details": row.details} for row in audit],
            # Corrections of the transfer, its checks, calving, treatments and predictions (FR2.46). Laboratory records
            # belong to no case, so a role that does not read the laboratory sees nothing of the laboratory here.
            "corrections": correction_rows(db, db.query(RecordCorrection).filter(
                RecordCorrection.organization_id == org_id, RecordCorrection.transfer_id == transfer_id)),
            "recipient_history": history(prior.filter(ETTransfer.recipient_id == transfer.recipient_id)) if transfer.recipient_id else {"total": 0, "items": []},
            "donor_history": history(prior.join(Embryo, ETTransfer.embryo_id == Embryo.embryo_id).filter(Embryo.donor_id == donor_id, Embryo.organization_id == org_id)) if donor_id else {"total": 0, "items": []},
            "limitations": "History includes earlier ET dates only, up to 100 most recent attempts per animal. Missing events and calving outcomes are not inferred."}
