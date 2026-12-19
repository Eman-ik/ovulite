"""CRUD API endpoints for Embryos."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from types import SimpleNamespace

from app.auth.dependencies import ET_WRITE_ROLES, LAB_READ_ROLES, LAB_WRITE_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.embryo import EmbryoCode, EmbryoCreate, EmbryoResponse, EmbryoUpdate
from app.schemas.embryo_bank import (BankStockCountCreate, EmbryoBankRecord, EmbryoFreezeCreate, EmbryoMoveCreate,
                                     EmbryoReleaseCreate, EmbryoThawCreate)
from app.services import embryo_bank
from app.services.embryo_bank import (bank_record, check_freezing_date, check_owner, check_status_change,
                                      leave_bank_if_out, move, thaw)
from app.services.corrections import CORRECTION_REASON, note_corrections
from app.services.update_rules import checked_changes
from app.services.versions import EXPECTED_VERSION, check_version
from app.services.voiding import VOID_REASON, refuse_while_used, void

router = APIRouter()

# Thaws are recorded by the laboratory and by the veterinarians, who thaw at the transfer (DEC-82, SRS §3.3).
THAW_ROLES = tuple(dict.fromkeys((*LAB_WRITE_ROLES, *ET_WRITE_ROLES)))


def _resolve_lab_links(
    db: Session, org_id: int, opu_id: Optional[int], ivf_batch_id: Optional[int]
) -> tuple[Optional[int], Optional[int]]:
    """Check an embryo's OPU session and IVF batch belong to this organization and to
    each other, and return the (opu_id, ivf_batch_id) to store. An IVF batch implies
    its OPU session, so a batch given without one takes the batch's session. Another organization's record and a
    missing one get the same answer, in the tenancy check's words (app/services/tenancy.py)."""
    if ivf_batch_id is not None:
        batch = db.query(IVFBatch).filter(
            IVFBatch.ivf_batch_id == ivf_batch_id, IVFBatch.organization_id == org_id
        ).first()
        if batch is None:
            raise HTTPException(status_code=422, detail="ivf_batch_id does not identify a record in your organization")
        if opu_id is not None and batch.opu_id != opu_id:
            raise HTTPException(status_code=422, detail="The IVF batch does not come from this OPU session.")
        return batch.opu_id, ivf_batch_id
    if opu_id is not None and db.query(OPUSession.opu_id).filter(
        OPUSession.opu_id == opu_id, OPUSession.organization_id == org_id
    ).first() is None:
        raise HTTPException(status_code=422, detail="opu_id does not identify a record in your organization")
    return opu_id, None


@router.get("/", response_model=PaginatedResponse[EmbryoResponse])
def list_embryos(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(25, ge=1, le=100),
    donor_id: Optional[int] = None,
    sire_id: Optional[int] = None,
    fresh_or_frozen: Optional[str] = None,
    status: Optional[str] = Query(None, description="Only embryos with this status, e.g. Transferable for the ET form"),
    code: Optional[str] = Query(None, max_length=20, description="An embryo's code, EM-2026-0042, or the start of one"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Embryo).filter(Embryo.organization_id == current_user.organization_id)
    if code and code.strip():
        q = q.filter(Embryo.code.ilike(f"{code.strip().replace('%', '').replace('_', '')}%"))
    if donor_id is not None:
        q = q.filter(Embryo.donor_id == donor_id)
    if sire_id is not None:
        q = q.filter(Embryo.sire_id == sire_id)
    if fresh_or_frozen:
        q = q.filter(Embryo.fresh_or_frozen == fresh_or_frozen)
    if status:
        q = q.filter(Embryo.status == status)
    total = q.count()
    items = q.order_by(Embryo.embryo_id).offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=items, total=total, page=page, page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/codes", response_model=list[EmbryoCode])
def embryo_codes(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Every embryo's code by its number (DEC-188): screens that know an embryo only by its number name it by its code."""
    return [EmbryoCode(embryo_id=i, code=c) for i, c in db.query(Embryo.embryo_id, Embryo.code)
            .filter(Embryo.organization_id == current_user.organization_id, Embryo.code.isnot(None))
            .order_by(Embryo.embryo_id)]


@router.get("/{embryo_id}", response_model=EmbryoResponse)
def get_embryo(embryo_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    e = db.query(Embryo).filter(
        Embryo.embryo_id == embryo_id, Embryo.organization_id == current_user.organization_id
    ).first()
    if not e:
        raise HTTPException(status_code=404, detail="Embryo not found")
    return e


@router.post("/", response_model=EmbryoResponse, status_code=status.HTTP_201_CREATED)
def create_embryo(
    payload: EmbryoCreate, db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    values = payload.model_dump()
    values["opu_id"], values["ivf_batch_id"] = _resolve_lab_links(
        db, current_user.organization_id, values["opu_id"], values["ivf_batch_id"]
    )
    # BR3.4 (DEC-107 step 16): the donor, sire and OPU date come from the IVF batch; one that disagrees is refused.
    from app.services import embryo_lineage

    embryo_lineage.check(db, values, fill=True)
    if values.get("ivf_batch_id"):  # FR3.13: within its batch's cleaved and blastocyst counts
        from app.services import lab_chain

        lab_chain.check_new_embryos(db, db.get(IVFBatch, values["ivf_batch_id"]), [values.get("stage")])
    values["origin"] = embryo_lineage.origin_for(values.get("ivf_batch_id"), values.get("origin"))  # FR3.5
    check_status_change(SimpleNamespace(status=None), values.get("status"))
    e = Embryo(**values, organization_id=current_user.organization_id)
    check_freezing_date(db, e)
    check_owner(db, e)
    db.add(e)
    db.commit()
    db.refresh(e)
    return e


@router.put("/{embryo_id}", response_model=EmbryoResponse)
def update_embryo(
    embryo_id: int, payload: EmbryoUpdate, reason: Optional[str] = CORRECTION_REASON, version: int | None = EXPECTED_VERSION, db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_WRITE_ROLES)),
):
    """Edit an embryo. Changing a recorded date or its donor, sire, OPU session or IVF batch needs `reason` (FR2.46)."""
    e = db.query(Embryo).filter(
        Embryo.embryo_id == embryo_id, Embryo.organization_id == current_user.organization_id
    ).first()
    if not e:
        raise HTTPException(status_code=404, detail="Embryo not found")
    check_version(db, e, version)
    values = checked_changes(e, payload, EmbryoCreate)
    if "opu_id" in values or "ivf_batch_id" in values:
        # Check the link as it will stand after this update, not just the fields sent.
        values["opu_id"], values["ivf_batch_id"] = _resolve_lab_links(
            db, current_user.organization_id,
            values.get("opu_id", e.opu_id), values.get("ivf_batch_id", e.ivf_batch_id),
        )
    from app.services import embryo_lineage

    if any(field in values for field in ("ivf_batch_id", *embryo_lineage.LINEAGE_FIELDS)):
        # The lineage as the record would stand after this update (BR3.4); nothing unasked is filled in.
        standing = {field: getattr(e, field) for field in ("ivf_batch_id", *embryo_lineage.LINEAGE_FIELDS)}
        embryo_lineage.check(db, {**standing, **values}, fill=False)
    if "ivf_batch_id" in values or "origin" in values:
        # SRS FR3.5: a batch given makes it IVF; one taken away needs the origin it came from instead. An imported
        # embryo with no origin recorded keeps none until one of the two is set.
        batch = values.get("ivf_batch_id", e.ivf_batch_id)
        asked = values.get("origin") if "origin" in values else (None if batch is not None else e.origin)
        values["origin"] = embryo_lineage.origin_for(batch, asked)
    if "status" in values:
        check_status_change(e, values["status"])
    note_corrections(db, e, values, reason, current_user)
    for key, value in values.items():
        setattr(e, key, value)
    check_freezing_date(db, e)
    check_owner(db, e)
    leave_bank_if_out(e)
    db.commit()
    db.refresh(e)
    return e


# ── The frozen embryo bank (migration 029, FR3.16 to FR3.20, FR3.23) ──────────────

def _owned(db: Session, embryo_id: int, user: User) -> Embryo:
    embryo = db.query(Embryo).filter(Embryo.embryo_id == embryo_id,
                                     Embryo.organization_id == user.organization_id).first()
    if embryo is None:
        raise HTTPException(status_code=404, detail="Embryo not found")
    return embryo


@router.get("/bank/summary")
def bank_summary(db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_READ_ROLES))) -> dict:
    """SRS FR3.22: the bank by tank, by owner and by donor x sire pairing."""
    return embryo_bank.bank_summary(db, current_user.organization_id)


@router.get("/bank/counts")
def bank_counts(db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_READ_ROLES))) -> list[dict]:
    """SRS FR3.22: the physical stock counts, newest first, each with its difference from the records."""
    return embryo_bank.stock_counts(db, current_user.organization_id)


@router.post("/bank/counts", status_code=status.HTTP_201_CREATED)
def record_bank_count(payload: BankStockCountCreate, db: Session = Depends(get_db),
                      current_user: User = Depends(require_role(*LAB_WRITE_ROLES))) -> dict:
    """SRS FR3.22: record a physical count; the records' number for the same place is kept beside it."""
    row = embryo_bank.record_count(db, current_user.organization_id, payload.tank, payload.canister,
                                   payload.counted_on, payload.straws_counted, payload.notes, current_user)
    db.commit()
    return next(c for c in embryo_bank.stock_counts(db, current_user.organization_id) if c["count_id"] == row.count_id)


@router.post("/{embryo_id}/release", response_model=EmbryoResponse)
def release_embryo(embryo_id: int, payload: EmbryoReleaseCreate, version: int | None = EXPECTED_VERSION,
                   db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    """SRS FR3.15: release the embryo to a client or record it sold; final, out of the inventory, not discarded."""
    embryo = _owned(db, embryo_id, current_user)
    check_version(db, embryo, version)
    embryo_bank.release(db, embryo, payload.released_on, payload.released_to, payload.notes)
    db.commit()
    db.refresh(embryo)
    return embryo


@router.get("/{embryo_id}/description")
def describe_embryo(embryo_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> dict:
    """SRS FR6.20: one embryo described from its own records and the installed models' kept results, by its ID only."""
    from app.services.embryo_description import describe

    embryo = db.query(Embryo).filter(Embryo.embryo_id == embryo_id,
                                     Embryo.organization_id == current_user.organization_id).first()
    if embryo is None:
        raise HTTPException(status_code=404, detail="Embryo not found")
    return describe(db, current_user, embryo)


@router.get("/{embryo_id}/bank", response_model=EmbryoBankRecord)
def embryo_bank_record(embryo_id: int, db: Session = Depends(get_db),
                       current_user: User = Depends(get_current_user)) -> dict:
    """Where the embryo is, how and when it was frozen, whose it is, its moves and its thaw. What was never recorded
    is said so: "location not recorded", "freezing date not recorded" (FR3.23)."""
    return bank_record(db, _owned(db, embryo_id, current_user))


@router.post("/{embryo_id}/freeze", response_model=EmbryoBankRecord)
def freeze_embryo(embryo_id: int, payload: EmbryoFreezeCreate, version: int | None = EXPECTED_VERSION,
                  db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_WRITE_ROLES))) -> dict:
    """Freeze a fresh embryo (DEC-180): its day, how, by whom and the straw's label; the storage end follows from its
    order, and an order that stores none of its embryos refuses it. It is then placed in a straw (``/moves``)."""
    embryo = _owned(db, embryo_id, current_user)
    check_version(db, embryo, version)
    embryo_bank.freeze(db, embryo, payload.freezing_date, payload.freezing_method, payload.frozen_by_technician_id,
                       payload.straw_label, payload.notes)
    db.commit()
    db.refresh(embryo)
    return bank_record(db, embryo)


@router.post("/{embryo_id}/moves", response_model=EmbryoBankRecord, status_code=status.HTTP_201_CREATED)
def move_embryo(embryo_id: int, payload: EmbryoMoveCreate, version: int | None = EXPECTED_VERSION,
                db: Session = Depends(get_db), current_user: User = Depends(require_role(*LAB_WRITE_ROLES))) -> dict:
    """Place a frozen embryo in the bank, or move it to another straw (FR3.16, FR3.19); audited."""
    embryo = _owned(db, embryo_id, current_user)
    check_version(db, embryo, version)
    move(db, embryo, payload.to_location_id, payload.moved_on, payload.technician_id, payload.notes, current_user)
    db.commit()
    db.refresh(embryo)
    return bank_record(db, embryo)


@router.post("/{embryo_id}/thaw", response_model=EmbryoBankRecord, status_code=status.HTTP_201_CREATED)
def thaw_embryo(embryo_id: int, payload: EmbryoThawCreate, version: int | None = EXPECTED_VERSION,
                db: Session = Depends(get_db), current_user: User = Depends(require_role(*THAW_ROLES))) -> dict:
    """Record the thaw (FR3.20): the embryo leaves the bank, Thawed if it survived, otherwise Discarded ("failed
    thaw"). The laboratory and the veterinarians record thaws (DEC-82)."""
    embryo = _owned(db, embryo_id, current_user)
    check_version(db, embryo, version)
    thaw(db, embryo, payload.thawed_at, payload.survived, payload.technician_id, payload.stage, payload.grade,
         payload.notes, current_user)
    db.commit()
    db.refresh(embryo)
    return bank_record(db, embryo)


@router.delete("/{embryo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_embryo(embryo_id: int, reason: str = VOID_REASON, db: Session = Depends(get_db),
                  current_user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    """Void an embryo entered in error (SRS FR2.47): kept, left out of every count."""
    e = db.query(Embryo).filter(
        Embryo.embryo_id == embryo_id, Embryo.organization_id == current_user.organization_id
    ).first()
    if not e:
        raise HTTPException(status_code=404, detail="Embryo not found")
    refuse_while_used(db.query(ETTransfer).filter(ETTransfer.embryo_id == embryo_id,
                                                  ETTransfer.organization_id == current_user.organization_id).count(),
                      "transfer(s)")
    void(e, current_user, reason)
    db.commit()
