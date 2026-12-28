"""CRUD API endpoints for OPU Sessions."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload, selectinload

from app.auth.dependencies import OPU_WRITE_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.donor import Donor
from app.models.embryo import Embryo
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.opu_session_donor import OPUSessionDonor
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.opu_session import OPUSessionBase, OPUSessionCreate, OPUSessionResponse, OPUSessionUpdate
from app.services.record_issues import broken_rules
from app.services import animal_status, lab_chain, lab_fit, order_spine
from app.services.corrections import CORRECTION_REASON, note_corrections
from app.services.tenancy import check_values
from app.services.update_rules import checked_changes
from app.services.versions import EXPECTED_VERSION, check_version
from app.services.voiding import VOID_REASON, refuse_while_used, void

router = APIRouter()


def _build_detail(s: OPUSession) -> dict:
    d = {c.name: getattr(s, c.name) for c in s.__table__.columns}
    d["donor_tag"] = s.donor_label
    d["donors"] = [{"donor_id": link.donor_id, "tag_id": link.donor.tag_id if link.donor else None,
                    "position": link.position, "donor_tag_as_recorded": link.donor_tag_as_recorded,
                    "order_line_id": link.order_line_id, "order_label": order_spine.order_label(link)}
                   for link in s.donor_links]
    d["pooled"] = s.pooled
    d["technician_name"] = s.technician.name if s.technician else None
    d["order_label"] = order_spine.order_label(s)
    d["order_id"] = s.order_line.order_id if s.order_line else None
    d["data_issues"] = broken_rules(OPUSessionBase, d)  # FR2.49, REL-10
    return d


def _with_joins(db: Session):
    return db.query(OPUSession).options(
        joinedload(OPUSession.donor), joinedload(OPUSession.technician),
        selectinload(OPUSession.donor_links).joinedload(OPUSessionDonor.donor),
    )


def _donor_ids(payload) -> list[int] | None:
    """The donors a payload names, or None when it names none. Both fields must agree when both are sent."""
    sent = payload.model_fields_set
    if "donor_ids" in sent and payload.donor_ids is not None:
        if "donor_id" in sent and payload.donor_id is not None and payload.donor_ids != [payload.donor_id]:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "Send donor_ids alone for a pooled session; donor_id names a single donor")
        return payload.donor_ids
    if "donor_id" in sent and payload.donor_id is not None:
        return [payload.donor_id]
    return None


def _check_donors_available(db: Session, donor_ids: list[int] | None, opu_date) -> None:
    """SRS FR2.27: no OPU session for a donor sold or moved, dead, culled or deactivated on or before its date."""
    for donor_id in donor_ids or []:
        animal_status.refuse_if_unavailable(db.get(Donor, donor_id), opu_date)


def _set_donors(db: Session, s: OPUSession, donor_ids: list[int]) -> None:
    """The session's donors, in this order; donor_id is the donor only when there is one (DEC-94)."""
    if s.donor_ids == donor_ids:
        return
    # No single donor while the rows change, so the listener in app/models/opu_session_donor.py stays out of it.
    s.donor_id = None
    if s.donor_links:
        s.donor_links.clear()
        db.flush()  # the old rows go first: (opu_id, position) is unique, and a flush inserts before it deletes
    for position, donor_id in enumerate(donor_ids, start=1):
        s.donor_links.append(OPUSessionDonor(donor_id=donor_id, position=position, organization_id=s.organization_id))
    s.donor_id = donor_ids[0] if len(donor_ids) == 1 else None


def _donor_lines(db: Session, org: int, payload, donor_ids: list[int], own_line) -> Optional[dict[int, int]]:
    """DEC-206: the pooled donors collected for another order line than the session's, checked; None when not sent."""
    if "donor_order_lines" not in payload.model_fields_set or payload.donor_order_lines is None:
        return None
    out: dict[int, int] = {}
    for item in payload.donor_order_lines:
        if item.donor_id not in donor_ids:
            raise HTTPException(422, f"donor_order_lines names donor {item.donor_id}, who is not among the session's donors")
        if len(donor_ids) < 2:
            raise HTTPException(422, "Only a pooled session's donors serve another order line: use order_line_id")
        if item.order_line_id != own_line:
            order_spine.check_lab_link(db, org, item.order_line_id, "an OPU session's donor")
            out[item.donor_id] = item.order_line_id
    return out


def _set_donor_lines(s: OPUSession, lines: dict[int, int]) -> None:
    for link in s.donor_links:
        link.order_line_id = lines.get(link.donor_id)


@router.get("/", response_model=PaginatedResponse[OPUSessionResponse])
def list_opu_sessions(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(25, ge=1, le=100),
    donor_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List OPU sessions with pagination, optionally filtered by donor."""
    q = _with_joins(db).filter(OPUSession.organization_id == current_user.organization_id)
    if donor_id is not None:
        # Pooled sessions count for each of their donors and say so (`pooled`), DEC-94.
        q = q.filter(OPUSession.donor_links.any(OPUSessionDonor.donor_id == donor_id))
    total = q.count()
    items = q.order_by(OPUSession.opu_id).offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=[_build_detail(s) for s in items], total=total, page=page, page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{opu_id}", response_model=OPUSessionResponse)
def get_opu_session(opu_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    s = _with_joins(db).filter(
        OPUSession.opu_id == opu_id, OPUSession.organization_id == current_user.organization_id
    ).first()
    if not s:
        raise HTTPException(status_code=404, detail="OPU session not found")
    return _build_detail(s)


@router.post("/", response_model=OPUSessionResponse, status_code=status.HTTP_201_CREATED)
def create_opu_session(
    payload: OPUSessionCreate, confirm_mismatch: bool = False,  # DEC-206: another donor or breed, or the same OPU twice
    db: Session = Depends(get_db), current_user: User = Depends(require_role(*OPU_WRITE_ROLES)),
):
    donor_ids = _donor_ids(payload)
    _check_donors_available(db, donor_ids, payload.opu_date)  # FR2.27
    order_spine.check_lab_link(db, current_user.organization_id, payload.order_line_id, "an OPU session")  # DEC-172
    lines = _donor_lines(db, current_user.organization_id, payload, donor_ids or [], payload.order_line_id)
    lab_fit.ask(lab_fit.session_notes(db, current_user.organization_id, payload.order_line_id, donor_ids or [],
                                      payload.opu_date, donor_lines=lines), confirm_mismatch)
    s = OPUSession(**payload.model_dump(exclude={"donor_id", "donor_ids", "donor_order_lines"}),
                   organization_id=current_user.organization_id)
    db.add(s)
    _set_donors(db, s, donor_ids)
    _set_donor_lines(s, lines or {})
    db.commit()
    db.refresh(s)
    return _build_detail(s)


@router.put("/{opu_id}", response_model=OPUSessionResponse)
def update_opu_session(
    opu_id: int, payload: OPUSessionUpdate, reason: Optional[str] = CORRECTION_REASON, version: int | None = EXPECTED_VERSION,
    confirm_mismatch: bool = False,  # DEC-206
    db: Session = Depends(get_db), current_user: User = Depends(require_role(*OPU_WRITE_ROLES)),
):
    """Edit an OPU session. Changing its recorded date or donors needs `reason` (SRS FR2.46)."""
    s = db.query(OPUSession).filter(
        OPUSession.opu_id == opu_id, OPUSession.organization_id == current_user.organization_id
    ).first()
    if not s:
        raise HTTPException(status_code=404, detail="OPU session not found")
    check_version(db, s, version)
    donor_ids = _donor_ids(payload)
    changes = {key: value for key, value in checked_changes(s, payload, OPUSessionCreate).items()
               if key not in ("donor_id", "donor_ids", "donor_order_lines")}
    # The donors are one key field, single or pooled (migration 021). A donor of another organization, or none, is
    # refused as such before a reason is asked for.
    for donor in donor_ids or []:
        check_values(db, s, {"donor_id": donor})
    if donor_ids is not None or "opu_date" in changes:  # FR2.27: the session's donors on its date, as it will stand
        _check_donors_available(db, donor_ids if donor_ids is not None else list(s.donor_ids),
                                changes.get("opu_date", s.opu_date))
    # FR3.13: the session's IVM and IVF batches must still fit; its embryos follow a corrected date or donors.
    lab_chain.check_opu(db, s, changes)
    if changes.get("order_line_id") not in (None, s.order_line_id):
        order_spine.check_lab_link(db, current_user.organization_id, changes["order_line_id"], "an OPU session")
    will_be = donor_ids if donor_ids is not None else list(s.donor_ids)
    own_line = changes.get("order_line_id", s.order_line_id)
    lines = _donor_lines(db, current_user.organization_id, payload, will_be, own_line)
    kept = {link.donor_id: link.order_line_id for link in s.donor_links if link.order_line_id is not None}
    if lines is None:  # not sent: each donor still in the session keeps the line it had (DEC-206)
        lines = {d: line for d, line in kept.items() if d in will_be and line != own_line}
    if donor_ids is not None or lines != kept or {"opu_date", "order_line_id"} & changes.keys():  # what the edit touches
        lab_fit.ask(lab_fit.session_notes(db, current_user.organization_id, own_line, will_be,
                                          changes.get("opu_date", s.opu_date), s.opu_id, donor_lines=lines),
                    confirm_mismatch)
    before = {"opu_date": s.opu_date, **({"donor_ids": list(s.donor_ids)} if donor_ids is not None else {})}
    note_corrections(db, s, changes, reason, current_user,
                     also={"donors": (s.donor_ids, donor_ids)} if donor_ids is not None else None)
    for key, value in changes.items():
        setattr(s, key, value)
    if donor_ids is not None:
        _set_donors(db, s, donor_ids)
    _set_donor_lines(s, lines)
    lab_chain.follow_opu(db, s, before, reason, current_user)
    db.commit()
    db.refresh(s)
    return _build_detail(s)


@router.delete("/{opu_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_opu_session(opu_id: int, reason: str = VOID_REASON, db: Session = Depends(get_db),
                       current_user: User = Depends(require_role(*OPU_WRITE_ROLES))):
    """Void an OPU session entered in error (SRS FR2.47): kept, left out of every count."""
    s = db.query(OPUSession).filter(
        OPUSession.opu_id == opu_id, OPUSession.organization_id == current_user.organization_id
    ).first()
    if not s:
        raise HTTPException(status_code=404, detail="OPU session not found")
    org = current_user.organization_id
    refuse_while_used(db.query(IVFBatch).filter(IVFBatch.opu_id == opu_id, IVFBatch.organization_id == org).count()
                      + db.query(Embryo).filter(Embryo.opu_id == opu_id, Embryo.organization_id == org).count(),
                      "IVF batch(es) and embryo(s)")
    void(s, current_user, reason)
    db.commit()
