"""CRUD API endpoints for ET Transfers (the central entity)."""

import math
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload
from pydantic import ValidationError
from fastapi.encoders import jsonable_encoder
from app.models.case_metadata import CaseMetadata, CaseAudit
from app.models.organization import Organization

from app.middleware.error_handler import public_errors
from app.auth.dependencies import ET_WRITE_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.embryo import Embryo
from app.models.embryo_bank import EmbryoThaw
from app.models.calving_record import CalvingRecord
from app.models.et_transfer import ETTransfer
from app.models.pregnancy_check import PregnancyCheck
from app.services.recipient_availability import recipient_availability
from app.models.protocol import Protocol
from app.models.recipient import Recipient
from app.models.technician import Technician
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.et_transfer import (
    ETTransferCreate,
    ETTransferDetail,
    ETTransferNew,
    ETTransferResponse,
    ETTransferUpdate,
)
from app.services import (
    case_search, field_checks, field_rules, lab_timing, order_deliveries, order_handoffs, protocol_rules,
)
from app.services.corrections import CORRECTION_REASON, follow_outcome, note_corrections
from app.services.embryo_bank import check_transferable, link_thaw, released_status
from app.services.versions import EXPECTED_VERSION, check_version
from app.services.transfer_labels import et_label  # noqa: F401  (kept importable from here)
from app.services.pregnancy_results import normalize_pregnancy_result
from app.services.voiding import INCLUDE_VOIDED, VOID_REASON, refuse_while_used, void, voided_view

router = APIRouter()


def _validate_links(db, values, organization_id, transfer_id=None):
    if organization_id is None:
        raise HTTPException(403, "An organization is required")
    db.query(Organization).filter_by(organization_id=organization_id).with_for_update().one()
    for key, model, pk in (("recipient_id", Recipient, Recipient.recipient_id), ("embryo_id", Embryo, Embryo.embryo_id),
                           ("protocol_id", Protocol, Protocol.protocol_id), ("technician_id", Technician, Technician.technician_id)):
        if values.get(key) is not None and not db.query(model).filter(pk == values[key], model.organization_id == organization_id).first():
            raise HTTPException(422, f"{key} does not identify a record in your organization")
    if values.get("et_number") is not None:
        query = db.query(ETTransfer).filter_by(organization_id=organization_id, et_number=values["et_number"])
        if transfer_id is not None:
            query = query.filter(ETTransfer.transfer_id != transfer_id)
        if query.first():
            raise HTTPException(409, "ET number already exists in your organization")


def _audit_snapshot(db, transfer, user, action, reason=None):
    metadata = db.query(CaseMetadata).filter_by(transfer_id=transfer.transfer_id, organization_id=user.organization_id).first()
    previous = dict(metadata.data) if metadata else None
    core = jsonable_encoder({column.name: getattr(transfer, column.name) for column in transfer.__table__.columns})
    if transfer.recipient:
        core.update(recipient_tag=transfer.recipient.tag_id, farm_location=transfer.farm_location)
    if transfer.embryo:
        embryo = transfer.embryo
        core.update(embryo_stage=embryo.stage, embryo_grade=embryo.grade, fresh_or_frozen=embryo.fresh_or_frozen,
                    donor_tag=embryo.donor.tag_id if embryo.donor else None, sire_name=embryo.sire.name if embryo.sire else None)
    data = {**(previous or {}), **core}
    if metadata is None:
        metadata = CaseMetadata(transfer_id=transfer.transfer_id, organization_id=user.organization_id, data=data,
                                source_type="real_internal" if action == "create" else "unclassified_legacy", source_reference="Manual record entry" if action == "create" else "Legacy record; original source not documented",
                                version=1, updated_by=user.username)
        db.add(metadata)
    else:
        metadata.data = data
        metadata.version += 1
        metadata.updated_by = user.username
    db.add(CaseAudit(transfer_id=transfer.transfer_id, organization_id=user.organization_id, action=action, actor=user.username,
                     details={"version": metadata.version, "before": previous, "after": data, "source_type": metadata.source_type,
                              **({"reason": reason} if reason else {})}))


def _clean_pregnancy_result(value: str | None) -> str | None:
    """Pregnant, Open or Recheck, or None when unrecognised. The dashboard, case and report readers import this."""
    return normalize_pregnancy_result(value)


def _data_issues(values: dict) -> list[str]:
    """Input rules a stored record breaks, e.g. one loaded before the rules existed.

    The record is still returned. Failing the response instead would hide it, and every other record on the page.
    """
    try:
        ETTransferCreate.model_validate({key: values.get(key) for key in ETTransferCreate.model_fields})
    except ValidationError as error:
        return [item["msg"].removeprefix("Value error, ") for item in error.errors()]
    return []


def _open_questions(db, organization_id, transfer_ids) -> dict[int, int]:
    """Review flags per transfer not yet closed: questions an import recorded instead of resolving.

    Since migration 032 they are records in review_flags (app/services/review_flags.py), answered and closed in the
    review queue; case_metadata.data.review_flags keeps the import's own copy.
    """
    from app.services.review_flags import unresolved_per_transfer

    return unresolved_per_transfer(db, organization_id, transfer_ids)


def _build_detail(t: ETTransfer, open_questions: int = 0) -> dict:
    """Build ETTransferDetail dict with joined entity names."""
    d = {c.name: getattr(t, c.name) for c in t.__table__.columns}
    d["data_issues"] = _data_issues(d)
    d["timing_flags"] = lab_timing.transfer_flags(t)  # FR3.14: flagged, never refused
    d["field_warnings"] = field_checks.transfer_warnings(t)  # FR4.16, FR4.17, FR4.22, FR4.25: warned, never refused
    d["open_questions"] = open_questions
    d["pc1_result"] = _clean_pregnancy_result(t.pc1_result)
    d["donor_tag"] = t.embryo.donor.tag_id if t.embryo and t.embryo.donor else None
    d["donor_breed"] = t.embryo.donor.breed if t.embryo and t.embryo.donor else None
    d["sire_name"] = t.embryo.sire.name if t.embryo and t.embryo.sire else None
    d["recipient_tag"] = t.recipient.tag_id if t.recipient else None
    d["client_name"] = t.client.name if t.client else None
    d["technician_name"] = t.technician.name if t.technician else None
    d["protocol_name"] = t.protocol.name if t.protocol else None
    d["embryo_stage"] = t.embryo.stage if t.embryo else None
    d["embryo_grade"] = t.embryo.grade if t.embryo else None
    d["fresh_or_frozen"] = t.embryo.fresh_or_frozen if t.embryo else None
    return d


@router.get("/", response_model=PaginatedResponse[ETTransferDetail])
def list_transfers(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(25, ge=1, le=100),
    search: Optional[str] = Query(None, description="ET number, recipient tag (now or earlier), donor tag, sire, "
                                  "embryo identifier, farm or client; partial (SRS FR2.7)"),
    protocol_id: Optional[int] = None,
    technician_id: Optional[int] = None,
    pc1_result: Optional[str] = None,
    farm: Optional[str] = Query(None, description="The transfer's farm, whole name in any letter case (FR2.8)"),
    client_id: Optional[int] = Query(None, description="The transfer's client (FR2.8)"),
    date_from: Optional[date] = Query(None, description="Transfers on or after this day (FR2.8)"),
    date_to: Optional[date] = Query(None, description="Transfers on or before this day (FR2.8)"),
    et_number: Optional[int] = Query(None, description="The register's ET number (not the transfer_id)."),
    issues: Optional[Literal["any", "entry_rules", "open_questions", "timing"]] = Query(
        None, description="Only transfers with unresolved data-quality issues: stored values that break an entry "
                          "rule, open review questions from an import, implausible timing (FR3.14), or any."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List ET transfers with pagination, filters, and joined entity names."""
    q = db.query(ETTransfer).options(
        joinedload(ETTransfer.embryo).joinedload(Embryo.donor),
        joinedload(ETTransfer.embryo).joinedload(Embryo.sire),
        joinedload(ETTransfer.embryo).joinedload(Embryo.opu_session),
        joinedload(ETTransfer.recipient),
        joinedload(ETTransfer.client),
        joinedload(ETTransfer.technician),
        joinedload(ETTransfer.protocol),
    ).filter(ETTransfer.organization_id == current_user.organization_id)
    q = case_search.filtered(q, current_user.organization_id, search=search, farm=farm, client_id=client_id,
                             date_from=date_from, date_to=date_to)  # SRS FR2.7, FR2.8
    if protocol_id is not None:
        q = q.filter(ETTransfer.protocol_id == protocol_id)
    if technician_id is not None:
        q = q.filter(ETTransfer.technician_id == technician_id)
    if pc1_result:
        q = q.filter(ETTransfer.pc1_result == pc1_result)
    if et_number is not None:
        q = q.filter(ETTransfer.et_number == et_number)

    q = q.order_by(ETTransfer.transfer_id)
    org_id = current_user.organization_id
    if issues:
        # Both kinds are computed per record (entry rules in Python, flags inside JSON), so filter after loading.
        rows = q.all()
        questions = _open_questions(db, org_id, [t.transfer_id for t in rows])
        details = [_build_detail(t, questions.get(t.transfer_id, 0)) for t in rows]
        wanted = {
            "entry_rules": lambda d: bool(d["data_issues"]),
            "open_questions": lambda d: d["open_questions"] > 0,
            "timing": lambda d: bool(d["timing_flags"]),
            "any": lambda d: bool(d["data_issues"]) or d["open_questions"] > 0 or bool(d["timing_flags"]),
        }[issues]
        matching = [d for d in details if wanted(d)]
        total = len(matching)
        page_items = matching[(page - 1) * page_size:page * page_size]
    else:
        total = q.count()
        items = q.offset((page - 1) * page_size).limit(page_size).all()
        questions = _open_questions(db, org_id, [t.transfer_id for t in items])
        page_items = [_build_detail(t, questions.get(t.transfer_id, 0)) for t in items]
    return PaginatedResponse(
        items=page_items,
        total=total, page=page, page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{transfer_id}", response_model=ETTransferDetail)
def get_transfer(
    transfer_id: int,
    include_voided: bool = INCLUDE_VOIDED,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    t = (
        db.query(ETTransfer)
        .execution_options(**voided_view(current_user, include_voided))
        .options(
            joinedload(ETTransfer.embryo).joinedload(Embryo.donor),
            joinedload(ETTransfer.embryo).joinedload(Embryo.sire),
            joinedload(ETTransfer.embryo).joinedload(Embryo.opu_session),
            joinedload(ETTransfer.recipient),
            joinedload(ETTransfer.client),
            joinedload(ETTransfer.technician),
            joinedload(ETTransfer.protocol),
        )
        .filter(
            ETTransfer.transfer_id == transfer_id,
            ETTransfer.organization_id == current_user.organization_id,
        )
        .first()
    )
    if not t:
        raise HTTPException(status_code=404, detail="Transfer not found")
    questions = _open_questions(db, current_user.organization_id, [t.transfer_id])
    return _build_detail(t, questions.get(t.transfer_id, 0))


def _check_embryo_available(db: Session, embryo_id, organization_id: int, exclude_transfer_id=None) -> None:
    """SRS BR4.2: an embryo already marked Transferred, or already in a transfer record, cannot be transferred again.

    A frozen embryo needs its thaw recorded first, and a Discarded one is refused (BR3.20, migration 029).
    """
    if embryo_id is None:
        return
    embryo = db.query(Embryo).filter(
        Embryo.embryo_id == embryo_id, Embryo.organization_id == organization_id
    ).first()
    if embryo is not None and embryo.status == "Transferred":
        raise HTTPException(409, "This embryo is already marked Transferred and cannot be transferred again.")
    # BR3.20 (migration 029): a frozen embryo only after its thaw is recorded; a Discarded one never.
    check_transferable(db, embryo)
    existing = db.query(ETTransfer).filter(
        ETTransfer.embryo_id == embryo_id, ETTransfer.organization_id == organization_id
    )
    if exclude_transfer_id is not None:
        existing = existing.filter(ETTransfer.transfer_id != exclude_transfer_id)
    if existing.first() is not None:
        raise HTTPException(409, "This embryo already has an embryo-transfer record.")


def _check_freezing_before(db: Session, embryo_id, et_date, organization_id: int, confirm_old: bool = False) -> None:
    """DR-5, FR3.17, FR4.13 (Phase 4d): the embryo's OPU, IVF, freezing and thaw all precede its transfer.

    Each date is named in the refusal. A day's thaw on the transfer's own day is in order; no stored transfer broke any
    of these on 22 November, so the check runs on every save.
    """
    if embryo_id is None or et_date is None:
        return
    embryo = db.query(Embryo).filter(Embryo.embryo_id == embryo_id, Embryo.organization_id == organization_id).first()
    if embryo is None:
        return
    session = embryo.opu_session if embryo.opu_session and embryo.opu_session.organization_id == organization_id else None
    batch = embryo.ivf_batch if embryo.ivf_batch and embryo.ivf_batch.organization_id == organization_id else None
    thaw = db.query(EmbryoThaw).filter(EmbryoThaw.embryo_id == embryo_id,
                                       EmbryoThaw.organization_id == organization_id).first()
    steps = [("ovum pickup (OPU)", session.opu_date if session else embryo.opu_date),
             ("fertilization (IVF)", batch.ivf_date if batch else None),
             ("freezing", embryo.freezing_date),
             ("thaw", thaw.thawed_at.date() if thaw else None)]
    for name, when in steps:
        if when is not None and et_date < when:
            raise HTTPException(422, f"The transfer is dated {et_date}, before its embryo's {name} on {when}; a case's "
                                "dates run OPU, IVF, freezing, thaw, then transfer (FR4.13, DR-5).")
    field_checks.check_fresh_age(embryo, et_date, confirm_old)  # DEC-202


def _check_recipient_available(db: Session, recipient_id, organization_id: int, on_date,
                               exclude_transfer_id=None) -> Optional[str]:
    """SRS FR4.15 (DEC-87): refuse a recipient who is pregnant or awaiting a check, naming the blocking transfer.
    Returns a notice that does not block, if there is one."""
    refusal, notice = recipient_availability(db, recipient_id, organization_id, on_date, exclude_transfer_id)
    if refusal:
        raise HTTPException(409, refusal)
    return notice


def _mark_embryo_transferred(db: Session, embryo_id, organization_id: int, transfer) -> None:
    """SRS FR4.6: saving a transfer sets its embryo's status to Transferred; its thaw names the transfer (FR3.20)."""
    if embryo_id is None:
        return
    embryo = db.query(Embryo).filter(Embryo.embryo_id == embryo_id, Embryo.organization_id == organization_id).first()
    if embryo is not None and embryo.status != "Transferred":
        embryo.status = "Transferred"
    link_thaw(db, embryo_id, transfer)


def _release_embryo(db: Session, embryo_id, organization_id: int, transfer_id: int) -> None:
    """A transfer moved to another embryo, or deleted, frees the one it named unless another transfer still uses it.

    A thawed embryo goes back to Thawed (it is never frozen again), a frozen one with no thaw recorded to Frozen, a fresh
    one to Transferable: the transfer that used it was undone.
    """
    if embryo_id is None:
        return
    still_used = db.query(ETTransfer.transfer_id).filter(
        ETTransfer.embryo_id == embryo_id, ETTransfer.organization_id == organization_id,
        ETTransfer.transfer_id != transfer_id,
    ).first()
    embryo = db.query(Embryo).filter(Embryo.embryo_id == embryo_id, Embryo.organization_id == organization_id).first()
    if embryo is not None and still_used is None and embryo.status == "Transferred":
        embryo.status = released_status(db, embryo)


def _ask_if_early(values: dict, before: dict, confirmed: bool) -> None:
    """DEC-206: a first or second check on the transfer's own fields dated very early is saved only when confirmed; an
    edit that leaves the dates as they were is not asked again."""
    if all(values.get(k) == before.get(k) for k in ("et_date", "pc1_date", "pc2_date")):
        return
    field_checks.check_check_day(values.get("et_date"), values.get("pc1_date"), False, confirmed)
    if values.get("pc1_result") == "Pregnant":
        field_checks.check_check_day(values.get("et_date"), values.get("pc2_date"), True, confirmed)


def next_et_number(db: Session, organization_id: int) -> int:
    """The organization's last ET number plus one, voided transfers included, so a number is never given twice
    (DEC-178). Called under the organization's row lock, which every transfer save takes first (_validate_links)."""
    last = (db.query(func.max(ETTransfer.et_number)).filter(ETTransfer.organization_id == organization_id)
            .execution_options(include_voided=True).scalar())
    return (last or 0) + 1


@router.post("/", response_model=ETTransferResponse, status_code=status.HTTP_201_CREATED)
def create_transfer(
    payload: ETTransferNew,
    override_reason: Optional[str] = field_rules.OVERRIDE_REASON,
    confirm_old_embryo: bool = False,  # DEC-202: a fresh embryo past day 9, confirmed by the person
    confirm_early_check: bool = False,  # DEC-206: a check dated very early, confirmed by the person
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    """Create a new ET transfer record."""
    _ask_if_early(payload.model_dump(), {}, confirm_early_check)
    _validate_links(db, payload.model_dump(), current_user.organization_id)
    _check_embryo_available(db, payload.embryo_id, current_user.organization_id)
    _check_freezing_before(db, payload.embryo_id, payload.et_date, current_user.organization_id, confirm_old_embryo)
    notice = _check_recipient_available(db, payload.recipient_id, current_user.organization_id, payload.et_date)
    # FR4.18: a recipient evaluated Not Recommended takes the transfer only with the reason; FR4.19: a reserved
    # embryo goes to its own recipient only, and the plan this transfer carries out is closed with it.
    override = field_rules.check_override(db, payload.recipient_id, current_user.organization_id, payload.et_date,
                                          override_reason)
    override = field_checks.no_cl_override(payload.cl_measure_mm, override_reason) or override  # FR4.17: no CL
    plan = field_rules.check_plans(db, payload.embryo_id, payload.recipient_id, current_user.organization_id)
    # DEC-174: an order's embryo goes to a recipient of the breed the order asks for.
    order_handoffs.check_recipient_breed(db, payload.embryo_id, payload.recipient_id, current_user.organization_id)
    # FR4.27: on natural heat, the observed estrus date; the heat day follows from it.
    heat = protocol_rules.transfer_heat(db, payload.protocol_id, payload.et_date, payload.estrus_date,
                                        payload.heat_day, payload.heat_observed)
    values = payload.model_dump()
    if values.get("et_number") is None:  # DEC-178: the next ET number, under the organization's lock (_validate_links)
        values["et_number"] = next_et_number(db, current_user.organization_id)
    transfer = ETTransfer(
        **{**values, **heat}, organization_id=current_user.organization_id,
        eligibility_override_reason=override,
    )
    order_handoffs.follow_embryo(db, transfer, current_user.organization_id)  # DEC-174: it serves the embryo's order
    db.add(transfer)
    db.flush()
    _mark_embryo_transferred(db, transfer.embryo_id, current_user.organization_id, transfer)
    field_rules.carry_out(db, plan, transfer, current_user)  # the plan is Done; an active cycle ends Transferred
    _audit_snapshot(db, transfer, current_user, "create")
    db.commit()
    db.refresh(transfer)
    transfer.notices = [notice] if notice else []
    transfer.timing_flags = lab_timing.transfer_flags(transfer)  # FR3.14: saved, and flagged
    transfer.field_warnings = field_checks.transfer_warnings(transfer)
    return transfer


@router.put("/{transfer_id}", response_model=ETTransferResponse)
def update_transfer(
    transfer_id: int,
    payload: ETTransferUpdate,
    reason: Optional[str] = CORRECTION_REASON,
    override_reason: Optional[str] = field_rules.OVERRIDE_REASON,
    confirm_old_embryo: bool = False,  # DEC-202: a fresh embryo past day 9, confirmed by the person
    confirm_early_check: bool = False,  # DEC-206: a check dated very early, confirmed by the person
    version: int | None = EXPECTED_VERSION,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    """Edit a transfer. Changing a recorded date, result, animal link or the ET number needs `reason` (SRS FR2.46)."""
    t = (
        db.query(ETTransfer)
        .filter(
            ETTransfer.transfer_id == transfer_id,
            ETTransfer.organization_id == current_user.organization_id,
        )
        .first()
    )
    if not t:
        raise HTTPException(status_code=404, detail="Transfer not found")
    check_version(db, t, version)
    combined = {key: getattr(t, key) for key in ETTransferCreate.model_fields}
    combined.update(payload.model_dump(exclude_unset=True))
    if t.et_number is not None and combined.get("et_number") is None:
        # SRS FR2.3: the ET number is the case identifier; a record saved without one may stay without one.
        raise HTTPException(422, "A transfer's ET number cannot be removed")
    try:
        ETTransferCreate.model_validate(combined)
    except ValidationError as error:
        # Where and what, never the stored or sent value (SEC-18).
        raise HTTPException(422, detail=public_errors(error.errors()))
    _validate_links(db, combined, current_user.organization_id, transfer_id)
    sent = payload.model_dump(exclude_unset=True)
    _ask_if_early(combined, {"et_date": t.et_date, "pc1_date": t.pc1_date, "pc2_date": t.pc2_date}, confirm_early_check)
    heat = protocol_rules.transfer_heat(  # FR4.27, when the edit touches what it is about
        db, combined.get("protocol_id"), combined.get("et_date"), combined.get("estrus_date"), combined.get("heat_day"),
        combined.get("heat_observed"), natural_heat_rule=bool({"protocol_id", "estrus_date", "et_date"} & sent.keys()))
    # Only a change of embryo is checked: the record's own embryo is Transferred, and editing must still work.
    new_embryo = payload.model_dump(exclude_unset=True).get("embryo_id", t.embryo_id)
    old_embryo = t.embryo_id
    if new_embryo != old_embryo:
        _check_embryo_available(db, new_embryo, current_user.organization_id, transfer_id)
    # An edit that leaves the embryo and the day as they are is not asked about its age again.
    _check_freezing_before(db, new_embryo, combined.get("et_date"), current_user.organization_id,
                           confirm_old_embryo or (new_embryo == old_embryo and combined.get("et_date") == t.et_date))
    # Likewise only a change of recipient is checked for availability (FR4.15).
    notice = None
    new_recipient = payload.model_dump(exclude_unset=True).get("recipient_id", t.recipient_id)
    if new_recipient != t.recipient_id:
        notice = _check_recipient_available(db, new_recipient, current_user.organization_id,
                                            combined.get("et_date"), transfer_id)
    # FR4.18 when the recipient or the date changes; FR4.19 when the embryo or the recipient does.
    override = None
    if new_recipient != t.recipient_id or combined.get("et_date") != t.et_date:
        override = field_rules.check_override(db, new_recipient, current_user.organization_id, combined.get("et_date"),
                                              override_reason)
    if "cl_measure_mm" in sent and sent["cl_measure_mm"] != t.cl_measure_mm:  # FR4.17: a CL size changed to none
        override = field_checks.no_cl_override(sent["cl_measure_mm"], override_reason) or override
    plan = None
    if new_embryo != old_embryo or new_recipient != t.recipient_id:
        plan = field_rules.check_plans(db, new_embryo, new_recipient, current_user.organization_id)
        order_handoffs.check_recipient_breed(db, new_embryo, new_recipient, current_user.organization_id)  # DEC-174
    # Asked last, once the edit is otherwise acceptable: a reason for each recorded key field it changes.
    before_pc1 = t.pc1_result
    corrections = note_corrections(db, t, payload.model_dump(exclude_unset=True), reason, current_user)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(t, key, value)
    for key, value in heat.items():  # FR4.27: the heat day from the estrus date; heat observed on natural heat
        setattr(t, key, value)
    db.flush()
    if override:
        t.eligibility_override_reason = override
    if new_embryo != old_embryo:
        _release_embryo(db, old_embryo, current_user.organization_id, transfer_id)
        _mark_embryo_transferred(db, new_embryo, current_user.organization_id, t)
        order_handoffs.follow_embryo(db, t, current_user.organization_id)  # DEC-174
    if plan is not None:
        field_rules.carry_out(db, plan, t, current_user)
    follow_outcome(db, t, before_pc1, reason, current_user)
    db.expire(t, ["recipient", "embryo", "protocol", "technician"])
    _audit_snapshot(db, t, current_user, "correction" if corrections else "update",
                    reason.strip() if corrections else None)
    db.commit()
    db.refresh(t)
    t.notices = [notice] if notice else []
    t.timing_flags = lab_timing.transfer_flags(t)  # FR3.14: saved, and flagged
    t.field_warnings = field_checks.transfer_warnings(t)
    return t


@router.delete("/{transfer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transfer(
    transfer_id: int,
    reason: str = VOID_REASON,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    """Void a transfer entered in error (SRS FR2.47): it keeps its case record and history, is left out of every count,
    and frees its embryo. Its pregnancy checks are voided with it."""
    t = (
        db.query(ETTransfer)
        .filter(
            ETTransfer.transfer_id == transfer_id,
            ETTransfer.organization_id == current_user.organization_id,
        )
        .first()
    )
    if not t:
        raise HTTPException(status_code=404, detail="Transfer not found")
    org = current_user.organization_id
    # A calving or loss cannot be voided, and it would be left counting without its transfer.
    refuse_while_used(db.query(CalvingRecord).filter(CalvingRecord.transfer_id == transfer_id,
                                                     CalvingRecord.organization_id == org).count(),
                      "calving or loss record(s)")
    order_deliveries.refuse_unlinking(db, org, transfer_id=transfer_id, what=et_label(t))  # DEC-175
    void(t, current_user, reason)
    for check in db.query(PregnancyCheck).filter(PregnancyCheck.transfer_id == transfer_id,
                                                 PregnancyCheck.organization_id == org).all():
        void(check, current_user, f"Its transfer was voided: {t.void_reason}")
    db.add(CaseAudit(transfer_id=transfer_id, organization_id=org, action="void", actor=current_user.username,
                     details={"reason": t.void_reason}))
    _release_embryo(db, t.embryo_id, org, transfer_id)
    db.commit()
