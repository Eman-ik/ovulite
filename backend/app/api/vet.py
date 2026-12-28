"""Veterinarian / ET workflow: screening, pregnancy diagnosis, calving.

Writes are restricted to ``ET_WRITE_ROLES``; reads are open to any
authenticated role, matching the split used by the other clinical routers.

The one piece of coupling worth stating plainly: creating or editing a
pregnancy check keeps ``et_transfers.pc1_result``/``pc1_date`` in sync with
the earliest check for that transfer. Those columns are read by the
dashboard, the research surface, the analytics pipeline and the ML feature
builder, so they cannot simply be abandoned — but they are a derived view,
not a second place to record a diagnosis.
"""

from dataclasses import asdict
from datetime import date, timedelta

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session, joinedload

from app.services.pregnancy_course import sync_first_check as _sync_pc1  # the rule, shared with the results form
from app.services.recipient_availability import recipient_availability
from app.services.transfer_labels import FAILED, failed
from app.auth.dependencies import ADMIN_ROLES, ET_WRITE_ROLES, get_current_user, require_role
from app.database import get_db
from app.schemas.rules import Written
from app.models.calving_record import CalvingRecord
from app.models.et_transfer import ETTransfer
from app.models.pregnancy_check import PregnancyCheck
from app.services.voiding import VOID_REASON, void
from app.services.corrections import CORRECTION_REASON, follow_outcome, note_corrections
from app.services.versions import EXPECTED_VERSION, check_version
from app.models.protocol import Protocol
from app.models.protocol_log import ProtocolLog
from app.models.protocol_step import ProtocolStep
from app.models.recipient import Recipient
from app.models.recipient_evaluation import RecipientEvaluation
from app.models.synchronization_enrollment import SynchronizationEnrollment
from app.models.technician import Technician
from app.models.user import User
from app.services.synchronization import build_schedule
from app.services import order_handoffs, order_recipients, order_start, protocol_rules, worklist
from app.services import field_rules
from app.services.field_checks import check_check_day
from app.models.planned_transfer import PlannedTransfer
from app.schemas.field_rules import CycleEnd, PlannedTransferCancel, PlannedTransferCreate, PlannedTransferResponse
from app.schemas.worklist import WorklistResponse
from app.schemas.vet import (
    BoardCount,
    CalvingRecordCreate,
    CalvingRecordResponse,
    CalvingRecordUpdate,
    PregnancyCheckCreate,
    PregnancyCheckResponse,
    PregnancyCheckUpdate,
    RecipientEvaluationCreate,
    RecipientEvaluationResponse,
    RecipientEvaluationUpdate,
    EnrollmentCreate,
    EnrollmentScheduleResponse,
    EnrollmentUpdate,
    ProtocolStepCreate,
    ProtocolStepResponse,
    ProtocolStepUpdate,
    RetentionResponse,
    RetentionStage,
    TransferOutcomeChain,
    TreatmentLogCreate,
    VetBoardResponse,
)
from app.services.update_rules import checked_changes

router = APIRouter()

# A bovine pregnancy check outside this window is a data-entry error, not a
# late check. Migration 013's backfill surfaced 7 such rows (5 dated before
# their own transfer). Flagged on read rather than rejected on write, so an
# existing bad row stays visible instead of becoming uneditable.
PLAUSIBLE_CHECK_WINDOW = (0, 120)

# Nominal diagnosis milestones, used to bucket checks for retention. Bounds
# are midpoints between the conventional day-28/45/60 checks.
RETENTION_STAGES = (
    ("Day 28 (initial)", 0, 36),
    ("Day 45 (confirm)", 37, 52),
    ("Day 60+ (ongoing)", 53, 120),
)

# Same guard as the research surface: below this, a proportion is reported as
# null rather than as a percentage computed from a handful of animals.
MIN_RETENTION_N = 5


def _owned_transfer(db: Session, transfer_id: int, org_id: int) -> ETTransfer:
    transfer = (
        db.query(ETTransfer)
        .filter(ETTransfer.transfer_id == transfer_id, ETTransfer.organization_id == org_id)
        .first()
    )
    if transfer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transfer not found in your organization")
    return transfer


def _owned_recipient(db: Session, recipient_id: int, org_id: int) -> Recipient:
    recipient = (
        db.query(Recipient)
        .filter(Recipient.recipient_id == recipient_id, Recipient.organization_id == org_id)
        .first()
    )
    if recipient is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recipient not found in your organization")
    return recipient


def _owned_protocol(db: Session, protocol_id: int, org_id: int) -> Protocol:
    protocol = (
        db.query(Protocol)
        .filter(Protocol.protocol_id == protocol_id, Protocol.organization_id == org_id)
        .first()
    )
    if protocol is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Protocol not found in your organization")
    return protocol


def _owned_step(db: Session, step_id: int, org_id: int) -> ProtocolStep:
    step = (
        db.query(ProtocolStep)
        .filter(ProtocolStep.step_id == step_id, ProtocolStep.organization_id == org_id)
        .first()
    )
    if step is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Protocol step not found in your organization")
    return step


def _owned_enrollment(db: Session, enrollment_id: int, org_id: int) -> SynchronizationEnrollment:
    enrollment = (
        db.query(SynchronizationEnrollment)
        .options(
            joinedload(SynchronizationEnrollment.recipient),
            joinedload(SynchronizationEnrollment.protocol),
            joinedload(SynchronizationEnrollment.logs),
        )
        .filter(
            SynchronizationEnrollment.enrollment_id == enrollment_id,
            SynchronizationEnrollment.organization_id == org_id,
        )
        .first()
    )
    if enrollment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Enrollment not found in your organization")
    return enrollment


def _steps_by_protocol(db: Session, org_id: int) -> dict[int, list[ProtocolStep]]:
    """All step templates for the org, grouped — one query for the whole board."""
    grouped: dict[int, list[ProtocolStep]] = {}
    for step in db.query(ProtocolStep).filter(ProtocolStep.organization_id == org_id).all():
        grouped.setdefault(step.protocol_id, []).append(step)
    return grouped


def _schedule_response(
    db: Session, enrollment: SynchronizationEnrollment, org_id: int
) -> EnrollmentScheduleResponse:
    steps = (
        db.query(ProtocolStep)
        .filter(
            ProtocolStep.protocol_id == enrollment.protocol_id,
            ProtocolStep.organization_id == org_id,
        )
        .all()
    )
    return EnrollmentScheduleResponse(**asdict(build_schedule(enrollment, steps)), version=enrollment.version,
                                      **_outcome(enrollment))


def _outcome(enrollment: SynchronizationEnrollment) -> dict:
    """How the cycle ended (FR4.29, migration 035); all null while it is Active."""
    return {"outcome": enrollment.outcome, "outcome_reason": enrollment.outcome_reason, "ended_on": enrollment.ended_on}


def _check_response(check: PregnancyCheck) -> PregnancyCheckResponse:
    low, high = PLAUSIBLE_CHECK_WINDOW
    offset = check.days_post_transfer
    return PregnancyCheckResponse(
        check_id=check.check_id,
        transfer_id=check.transfer_id,
        check_date=check.check_date,
        days_post_transfer=offset,
        result=check.result,
        method=check.method,
        technician_id=check.technician_id,
        technician_name=check.technician.name if check.technician else None,
        notes=check.notes,
        implausible_offset=offset is not None and not (low <= offset <= high),
        created_at=check.created_at,
        updated_at=check.updated_at,
        version=check.version,
    )


def _refuse_check_before_transfer(check_date, transfer: ETTransfer) -> None:
    """SRS FR4.13, BR4.9: a check, a loss included, cannot precede its transfer; it would also be copied onto pc1."""
    if transfer.et_date and check_date and check_date < transfer.et_date:
        raise HTTPException(422, f"A pregnancy check ({check_date.isoformat()}) cannot be dated before its transfer ({transfer.et_date.isoformat()})")


def _ask_if_early(db: Session, transfer: ETTransfer, when, confirmed: bool, leave_out: Optional[int] = None) -> None:
    """DEC-206: a check dated very early is saved only when confirmed. It is a second check when an earlier check of the
    transfer (or its register's first check, where none was entered) said Pregnant; otherwise a first check."""
    if when is None:
        return
    earlier = [r for (r,) in db.query(PregnancyCheck.result).filter(
        PregnancyCheck.transfer_id == transfer.transfer_id, PregnancyCheck.check_date < when,
        *([PregnancyCheck.check_id != leave_out] if leave_out else []))]
    if not earlier and transfer.pc1_date and transfer.pc1_date < when and transfer.pc1_result:
        earlier = [transfer.pc1_result]
    check_check_day(transfer.et_date, when, "Pregnant" in earlier, confirmed)


def _calving_gestation(transfer: ETTransfer, calving_date, gestation_days):
    """The gestation to store for a calving, after SRS BR4.9's checks.

    A calving cannot precede its transfer. Without an entered gestation it is computed from the two dates, and a
    result outside 150-330 days is refused like an entered one outside that range: an early end is a loss.
    """
    if transfer.et_date is None or calving_date is None:
        return gestation_days
    if calving_date < transfer.et_date:
        raise HTTPException(422, f"A calving ({calving_date.isoformat()}) cannot be dated before its transfer ({transfer.et_date.isoformat()})")
    if gestation_days is not None:
        return gestation_days
    days = (calving_date - transfer.et_date).days
    if not 150 <= days <= 330:
        raise HTTPException(422, f"A calving {days} days after the transfer is outside 150-330 days of gestation; "
                            "if the pregnancy ended early, record a check of 'Lost' instead")
    return days


# ── Recipient evaluations ────────────────────────────────


@router.get("/recipients/{recipient_id}/evaluations", response_model=list[RecipientEvaluationResponse])
def list_evaluations(
    recipient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Screening history for one recipient, newest first."""
    _owned_recipient(db, recipient_id, current_user.organization_id)
    rows = (
        db.query(RecipientEvaluation)
        .options(joinedload(RecipientEvaluation.technician), joinedload(RecipientEvaluation.recipient))
        .filter(
            RecipientEvaluation.recipient_id == recipient_id,
            RecipientEvaluation.organization_id == current_user.organization_id,
        )
        .order_by(RecipientEvaluation.evaluation_date.desc())
        .all()
    )
    return [
        RecipientEvaluationResponse(
            **{c.name: getattr(r, c.name) for c in RecipientEvaluation.__table__.columns},
            recipient_tag=r.recipient.tag_id if r.recipient else None,
            technician_name=r.technician.name if r.technician else None,
            order_code=order_recipients.order_code_of_line(db, r.order_line_id),
        )
        for r in rows
    ]


@router.post(
    "/recipients/{recipient_id}/evaluations",
    response_model=RecipientEvaluationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_evaluation(
    recipient_id: int,
    payload: RecipientEvaluationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    """Record a pre-transfer assessment.

    Valid with no transfer attached — that is the screened-and-rejected case,
    and losing it would make screening effectiveness unmeasurable.
    """
    recipient = _owned_recipient(db, recipient_id, current_user.organization_id)
    values = payload.model_dump()
    order_recipients.check_evaluation_line(db, current_user.organization_id, values.get("order_line_id"), recipient)

    if values.get("transfer_id") is not None:
        _owned_transfer(db, values["transfer_id"], current_user.organization_id)
    if values.get("technician_id") is not None:
        exists = (
            db.query(Technician)
            .filter(
                Technician.technician_id == values["technician_id"],
                Technician.organization_id == current_user.organization_id,
            )
            .first()
        )
        if not exists:
            raise HTTPException(422, "technician_id does not identify a technician in your organization")

    evaluation = RecipientEvaluation(
        recipient_id=recipient_id, organization_id=current_user.organization_id, **values
    )
    db.add(evaluation)
    db.commit()
    db.refresh(evaluation)
    return RecipientEvaluationResponse(
        **{c.name: getattr(evaluation, c.name) for c in RecipientEvaluation.__table__.columns},
        recipient_tag=evaluation.recipient.tag_id if evaluation.recipient else None,
        technician_name=evaluation.technician.name if evaluation.technician else None,
        order_code=order_recipients.order_code_of_line(db, evaluation.order_line_id),
    )


@router.patch("/evaluations/{evaluation_id}", response_model=RecipientEvaluationResponse)
def update_evaluation(
    evaluation_id: int,
    payload: RecipientEvaluationUpdate,
    reason: str | None = CORRECTION_REASON,
    version: int | None = EXPECTED_VERSION,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    evaluation = (
        db.query(RecipientEvaluation)
        .filter(
            RecipientEvaluation.evaluation_id == evaluation_id,
            RecipientEvaluation.organization_id == current_user.organization_id,
        )
        .first()
    )
    if evaluation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Evaluation not found in your organization")

    check_version(db, evaluation, version)
    changes = checked_changes(evaluation, payload, RecipientEvaluationCreate)
    if changes.get("order_line_id") is not None:
        order_recipients.check_evaluation_line(db, current_user.organization_id, changes["order_line_id"],
                                               evaluation.recipient)
    note_corrections(db, evaluation, changes, reason, current_user)
    for field, value in changes.items():
        setattr(evaluation, field, value)
    db.commit()
    db.refresh(evaluation)
    return RecipientEvaluationResponse(
        **{c.name: getattr(evaluation, c.name) for c in RecipientEvaluation.__table__.columns},
        recipient_tag=evaluation.recipient.tag_id if evaluation.recipient else None,
        technician_name=evaluation.technician.name if evaluation.technician else None,
        order_code=order_recipients.order_code_of_line(db, evaluation.order_line_id),
    )


# ── Pregnancy checks ─────────────────────────────────────


@router.get("/transfers/{transfer_id}/pregnancy-checks", response_model=list[PregnancyCheckResponse])
def list_checks(
    transfer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _owned_transfer(db, transfer_id, current_user.organization_id)
    rows = (
        db.query(PregnancyCheck)
        .options(joinedload(PregnancyCheck.technician))
        .filter(PregnancyCheck.transfer_id == transfer_id)
        .order_by(PregnancyCheck.check_date)
        .all()
    )
    return [_check_response(r) for r in rows]


@router.post(
    "/transfers/{transfer_id}/pregnancy-checks",
    response_model=PregnancyCheckResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_check(
    transfer_id: int,
    payload: PregnancyCheckCreate,
    confirm_early_check: bool = False,  # DEC-206: a check dated very early, confirmed by the person
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    """Record a pregnancy diagnosis.

    ``days_post_transfer`` is computed here from the transfer date rather than
    accepted from the caller, so it cannot disagree with the two dates.
    """
    transfer = _owned_transfer(db, transfer_id, current_user.organization_id)
    _refuse_check_before_transfer(payload.check_date, transfer)
    _refuse_check_after_lost(transfer)
    _ask_if_early(db, transfer, payload.check_date, confirm_early_check)

    duplicate = (
        db.query(PregnancyCheck)
        .filter(
            PregnancyCheck.transfer_id == transfer_id,
            PregnancyCheck.check_date == payload.check_date,
        )
        .first()
    )
    if duplicate:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A check already exists for this transfer on that date — edit it instead",
        )

    offset = (payload.check_date - transfer.et_date).days if transfer.et_date else None
    check = PregnancyCheck(
        transfer_id=transfer_id,
        organization_id=current_user.organization_id,
        days_post_transfer=offset,
        **payload.model_dump(),
    )
    db.add(check)
    db.flush()
    _sync_pc1(db, transfer)
    db.commit()
    db.refresh(check)
    return _check_response(check)


# ── Lost to follow-up (SRS FR4.20, migration 033, DEC-105) ──────────────
class FollowUpLost(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    lost_on: date
    reason: Literal["Sold", "Died", "Moved", "Other", "Failed"]  # Failed: embryo not deposited (DEC-186)
    note: Optional[str] = Field(None, max_length=2000)

    @field_validator("lost_on")
    @classmethod
    def _not_future(cls, value: date) -> date:
        from app.services.record_dates import check_record_date

        return check_record_date(value, "The date")


def _refuse_check_after_lost(transfer: ETTransfer) -> None:
    """A transfer lost to follow-up takes no check, until an administrator corrects that record (FR2.46)."""
    if transfer.follow_up_lost_on is not None:
        what = (f"as failed (embryo not deposited) on {transfer.follow_up_lost_on.isoformat()}" if failed(transfer) else
                f"as lost to follow-up on {transfer.follow_up_lost_on.isoformat()} ({transfer.follow_up_lost_reason})")
        raise HTTPException(409, f"This transfer was recorded {what}; a check cannot follow. An administrator "
                            "corrects that record first.")


@router.post("/transfers/{transfer_id}/lost-to-follow-up")
def record_lost_to_follow_up(transfer_id: int, payload: FollowUpLost, db: Session = Depends(get_db),
                             current_user: User = Depends(require_role(*ET_WRITE_ROLES))):
    """The recipient could not be checked: kept apart from Open, left out of every rate, counted on its own."""
    from app.schemas.et_transfer import ETTransferResponse

    transfer = _owned_transfer(db, transfer_id, current_user.organization_id)
    if transfer.follow_up_lost_on is not None:
        raise HTTPException(409, "This transfer is already recorded as lost to follow-up.")
    has_check = db.query(PregnancyCheck.check_id).filter(PregnancyCheck.transfer_id == transfer_id).first()
    if transfer.pc1_result is not None or has_check is not None:
        raise HTTPException(409, "This transfer has a check result, so it was followed up; it is not lost to "
                                 "follow-up.")
    if transfer.et_date and payload.lost_on < transfer.et_date:
        raise HTTPException(422, "The recipient cannot be lost to follow-up before the transfer.")
    if payload.reason == FAILED and transfer.et_date and payload.lost_on != transfer.et_date:
        raise HTTPException(422, f"A failed transfer is recorded on the transfer's day, {transfer.et_date.isoformat()}: "
                            "the embryo was not deposited then.")
    note = (payload.note or "").strip() or None
    if payload.reason == "Other" and not note:
        raise HTTPException(422, "Say what happened: the reason is Other.")
    transfer.follow_up_lost_on, transfer.follow_up_lost_reason = payload.lost_on, payload.reason
    transfer.follow_up_lost_note, transfer.follow_up_lost_by_user_id = note, current_user.user_id
    db.commit()
    db.refresh(transfer)
    return ETTransferResponse.model_validate(transfer)


@router.delete("/transfers/{transfer_id}/lost-to-follow-up")
def clear_lost_to_follow_up(transfer_id: int, reason: Optional[str] = CORRECTION_REASON,
                            db: Session = Depends(get_db),
                            current_user: User = Depends(require_role(*ADMIN_ROLES))):
    """A correction (FR2.46): an administrator clears the record, saying why; the correction is kept."""
    from app.schemas.et_transfer import ETTransferResponse

    transfer = _owned_transfer(db, transfer_id, current_user.organization_id)
    if transfer.follow_up_lost_on is None:
        raise HTTPException(404, "This transfer is not recorded as lost to follow-up.")
    note_corrections(db, transfer, {}, reason, current_user, also={
        "follow_up_lost_on": (f"{transfer.follow_up_lost_on.isoformat()} ({transfer.follow_up_lost_reason})", None)})
    transfer.follow_up_lost_on = transfer.follow_up_lost_reason = None
    transfer.follow_up_lost_note = transfer.follow_up_lost_by_user_id = None
    db.commit()
    db.refresh(transfer)
    return ETTransferResponse.model_validate(transfer)


@router.patch("/pregnancy-checks/{check_id}", response_model=PregnancyCheckResponse)
def update_check(
    check_id: int,
    payload: PregnancyCheckUpdate,
    reason: str | None = CORRECTION_REASON,
    version: int | None = EXPECTED_VERSION,
    confirm_early_check: bool = False,  # DEC-206
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    check = (
        db.query(PregnancyCheck)
        .filter(
            PregnancyCheck.check_id == check_id,
            PregnancyCheck.organization_id == current_user.organization_id,
        )
        .first()
    )
    if check is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Check not found in your organization")

    check_version(db, check, version)
    changes = checked_changes(check, payload, PregnancyCheckCreate)
    transfer = _owned_transfer(db, check.transfer_id, current_user.organization_id)
    _refuse_check_before_transfer(changes.get("check_date", check.check_date), transfer)
    if "check_date" in changes:
        _ask_if_early(db, transfer, changes["check_date"], confirm_early_check, leave_out=check.check_id)
    before_pc1 = transfer.pc1_result
    note_corrections(db, check, changes, reason, current_user)
    for field, value in changes.items():
        setattr(check, field, value)

    if transfer.et_date and check.check_date:
        check.days_post_transfer = (check.check_date - transfer.et_date).days
    db.flush()
    _sync_pc1(db, transfer)
    follow_outcome(db, transfer, before_pc1, reason, current_user)
    db.commit()
    db.refresh(check)
    return _check_response(check)


@router.delete("/pregnancy-checks/{check_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_check(
    check_id: int,
    reason: str = VOID_REASON,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    """Void a check recorded in error (SRS FR2.47); the transfer's first-check result follows the checks left."""
    check = (
        db.query(PregnancyCheck)
        .filter(
            PregnancyCheck.check_id == check_id,
            PregnancyCheck.organization_id == current_user.organization_id,
        )
        .first()
    )
    if check is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Check not found in your organization")
    transfer = _owned_transfer(db, check.transfer_id, current_user.organization_id)
    was_source = transfer.pc1_date is not None and transfer.pc1_date == check.check_date
    before_pc1 = transfer.pc1_result
    void(check, current_user, reason)
    db.flush()
    _sync_pc1(db, transfer)
    # _sync_pc1 keeps a first-check result that no check row backs (imported ones). One that came from the check just
    # voided goes with it: a voided record leaves every figure (DR-34).
    remaining = db.query(PregnancyCheck).filter(PregnancyCheck.transfer_id == transfer.transfer_id).count()
    if was_source and not remaining:
        transfer.pc1_date, transfer.pc1_result = None, None
    follow_outcome(db, transfer, before_pc1, reason, current_user)
    db.commit()


# ── Calving ──────────────────────────────────────────────


@router.post(
    "/transfers/{transfer_id}/calving",
    response_model=CalvingRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_calving(
    transfer_id: int,
    payload: CalvingRecordCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    transfer = _owned_transfer(db, transfer_id, current_user.organization_id)
    gestation_days = _calving_gestation(transfer, payload.calving_date, payload.gestation_days)
    if transfer.calving_record is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This transfer already has a calving record — edit it instead"
        )

    values = {**payload.model_dump(), "gestation_days": gestation_days,
              # The basis follows the date (migration 022): a calving sent without one is 'not_recorded'.
              "date_basis": "recorded" if payload.calving_date is not None else "not_recorded"}

    record = CalvingRecord(
        transfer_id=transfer_id, organization_id=current_user.organization_id, **values
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.patch("/calving/{calving_id}", response_model=CalvingRecordResponse)
def update_calving(
    calving_id: int,
    payload: CalvingRecordUpdate,
    reason: str | None = CORRECTION_REASON,
    version: int | None = EXPECTED_VERSION,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    record = (
        db.query(CalvingRecord)
        .filter(
            CalvingRecord.calving_id == calving_id,
            CalvingRecord.organization_id == current_user.organization_id,
        )
        .first()
    )
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Calving record not found in your organization")
    check_version(db, record, version)
    changes = checked_changes(record, payload, CalvingRecordCreate)
    if "calving_date" in changes:
        # A date added, moved or removed: the basis follows it (migration 022), and gestation is recomputed from it.
        changes["date_basis"] = "recorded" if changes["calving_date"] is not None else "not_recorded"
        if changes["calving_date"] is not None:
            # The same rules as a new calving; a moved date without an entered gestation recomputes it.
            transfer = _owned_transfer(db, record.transfer_id, current_user.organization_id)
            changes["gestation_days"] = _calving_gestation(transfer, changes["calving_date"],
                                                           changes.get("gestation_days"))
        elif "gestation_days" not in changes:
            changes["gestation_days"] = None  # computed from a date that is no longer recorded
    note_corrections(db, record, changes, reason, current_user)
    for field, value in changes.items():
        setattr(record, field, value)
    db.commit()
    db.refresh(record)
    return record


# ── Read models ──────────────────────────────────────────


@router.get("/transfers/{transfer_id}/outcome-chain", response_model=TransferOutcomeChain)
def outcome_chain(
    transfer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Every diagnosis for one transfer, in order, plus its calving if any."""
    transfer = (
        db.query(ETTransfer)
        .options(
            joinedload(ETTransfer.recipient),
            joinedload(ETTransfer.pregnancy_checks).joinedload(PregnancyCheck.technician),
            joinedload(ETTransfer.calving_record),
        )
        .filter(
            ETTransfer.transfer_id == transfer_id,
            ETTransfer.organization_id == current_user.organization_id,
        )
        .first()
    )
    if transfer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transfer not found in your organization")

    checks = sorted(transfer.pregnancy_checks, key=lambda c: c.check_date)
    if transfer.calving_record:
        current = transfer.calving_record.outcome
    elif checks:
        current = {"Pregnant": "Pregnant (ongoing)", "Open": "Open", "Lost": "Pregnancy lost"}.get(
            checks[-1].result, checks[-1].result
        )
    else:
        current = "No diagnosis recorded"

    return TransferOutcomeChain(
        transfer_id=transfer.transfer_id,
        et_number=transfer.et_number,
        et_date=transfer.et_date,
        recipient_tag=transfer.recipient.tag_id if transfer.recipient else None,
        checks=[_check_response(c) for c in checks],
        calving=transfer.calving_record,
        current_status=current,
    )


@router.get("/retention", response_model=RetentionResponse)
def retention(
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Pregnancy retention across diagnosis milestones, then calving.

    Each stage's denominator is transfers that actually have a diagnosis in
    that window — not all transfers — so a stage nobody has checked yet reads
    as absent rather than as a wave of losses.
    """
    query = db.query(PregnancyCheck).join(ETTransfer).filter(
        PregnancyCheck.organization_id == current_user.organization_id
    )
    if date_from:
        query = query.filter(ETTransfer.et_date >= date_from)
    if date_to:
        query = query.filter(ETTransfer.et_date <= date_to)
    checks = query.all()

    # Bucket each transfer's checks by stage. Retention has to follow the same
    # animals: dividing one stage's rate by the previous stage's rate compares
    # two different cohorts and can exceed 100%, which is meaningless.
    by_stage: list[dict[int, PregnancyCheck]] = []
    for _, low, high in RETENTION_STAGES:
        stage_map: dict[int, PregnancyCheck] = {}
        for c in checks:
            offset = c.days_post_transfer
            if offset is None or not (low <= offset <= high):
                continue
            # Keep the earliest check in the window if a transfer has several.
            existing = stage_map.get(c.transfer_id)
            if existing is None or c.check_date < existing.check_date:
                stage_map[c.transfer_id] = c
        by_stage.append(stage_map)

    stages: list[RetentionStage] = []
    for index, (label, _, _) in enumerate(RETENTION_STAGES):
        stage_map = by_stage[index]
        n = len(stage_map)
        pregnant = sum(1 for c in stage_map.values() if c.result == "Pregnant")
        rate = round(pregnant / n * 100, 1) if n >= MIN_RETENTION_N else None

        retained = None
        if index > 0:
            previous = by_stage[index - 1]
            # Transfers pregnant at the previous stage AND re-checked at this
            # one — the only population for which retention is defined.
            paired = [
                tid
                for tid, prev in previous.items()
                if prev.result == "Pregnant" and tid in stage_map
            ]
            if len(paired) >= MIN_RETENTION_N:
                still = sum(1 for tid in paired if stage_map[tid].result == "Pregnant")
                retained = round(still / len(paired) * 100, 1)

        stages.append(
            RetentionStage(
                label=label, n=n, pregnant=pregnant, rate_pct=rate, retained_from_previous_pct=retained
            )
        )

    calvings = (
        db.query(CalvingRecord)
        .filter(CalvingRecord.organization_id == current_user.organization_id)
        .all()
    )
    live_birth = None
    if calvings:
        live = sum(1 for c in calvings if c.outcome == "Live Birth")
        live_birth = RetentionStage(
            label="Live Birth",
            n=len(calvings),
            pregnant=live,
            rate_pct=round(live / len(calvings) * 100, 1) if len(calvings) >= MIN_RETENTION_N else None,
            retained_from_previous_pct=None,
        )

    return RetentionResponse(
        stages=stages,
        live_birth_tracked=bool(calvings),
        live_birth=live_birth,
        note=(
            "Each stage counts only transfers with a diagnosis in that window, so an "
            "unchecked cohort does not appear as a loss. Retention is computed on the "
            "transfers that were pregnant at the previous stage AND re-checked at this one "
            "— dividing one stage's rate by another's would compare different animals and "
            f"can exceed 100%. Rates from fewer than {MIN_RETENTION_N} animals are withheld. "
            + (
                f"Live birth is computed from {len(calvings)} calving records."
                if calvings
                else "Live birth is not yet tracked: no calving records have been entered."
            )
        ),
    )


# ── Protocol step templates ──────────────────────────────


@router.get("/protocols/{protocol_id}/steps", response_model=list[ProtocolStepResponse])
def list_protocol_steps(
    protocol_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The step template for one protocol, in day order.

    An empty list is a real answer: this database's protocol names encode the
    drugs but not the days, so no protocol has a schedule until a vet enters
    one. Ovulite does not guess treatment days.
    """
    _owned_protocol(db, protocol_id, current_user.organization_id)
    return (
        db.query(ProtocolStep)
        .filter(
            ProtocolStep.protocol_id == protocol_id,
            ProtocolStep.organization_id == current_user.organization_id,
        )
        .order_by(ProtocolStep.day_offset, ProtocolStep.step_name)
        .all()
    )


@router.post(
    "/protocols/{protocol_id}/steps",
    response_model=ProtocolStepResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_protocol_step(
    protocol_id: int,
    payload: ProtocolStepCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    protocol_rules.check_step_allowed(_owned_protocol(db, protocol_id, current_user.organization_id))  # FR4.10
    duplicate = (
        db.query(ProtocolStep)
        .filter(
            ProtocolStep.protocol_id == protocol_id,
            ProtocolStep.day_offset == payload.day_offset,
            ProtocolStep.step_name == payload.step_name,
        )
        .first()
    )
    if duplicate:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This protocol already has a step with that name on that day",
        )
    step = ProtocolStep(
        protocol_id=protocol_id, organization_id=current_user.organization_id, **payload.model_dump()
    )
    db.add(step)
    db.commit()
    db.refresh(step)
    return step


@router.patch("/protocol-steps/{step_id}", response_model=ProtocolStepResponse)
def update_protocol_step(
    step_id: int,
    payload: ProtocolStepUpdate,
    version: int | None = EXPECTED_VERSION,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    step = _owned_step(db, step_id, current_user.organization_id)
    check_version(db, step, version)
    for field, value in checked_changes(step, payload, ProtocolStepCreate).items():
        setattr(step, field, value)
    db.commit()
    db.refresh(step)
    return step


@router.delete("/protocol-steps/{step_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_protocol_step(
    step_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    """Remove a step from the template.

    Refused while treatments have been logged against it: deleting would
    orphan a record of something that was actually administered.
    """
    step = _owned_step(db, step_id, current_user.organization_id)
    # Voided logs count too: they keep pointing at the step (migration 026).
    logged = (db.query(ProtocolLog).execution_options(include_voided=True)
              .filter(ProtocolLog.step_id == step_id).count())
    if logged:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{logged} treatment(s) are logged against this step, voided ones included; it cannot be deleted",
        )
    db.delete(step)
    db.commit()


# ── Enrollments ──────────────────────────────────────────


@router.post(
    "/enrollments", response_model=EnrollmentScheduleResponse, status_code=status.HTTP_201_CREATED
)
def create_enrollment(
    payload: EnrollmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    """Place a recipient on a protocol from a start date.

    Returns the derived schedule immediately, so the caller sees the treatment
    days without a second request — and sees at once if the protocol has no
    template defined.
    """
    _owned_recipient(db, payload.recipient_id, current_user.organization_id)
    _owned_protocol(db, payload.protocol_id, current_user.organization_id)
    # SRS FR4.15 (DEC-87): a recipient who is pregnant or awaiting a check is not enrolled in a new protocol.
    refusal, _notice = recipient_availability(db, payload.recipient_id, current_user.organization_id,
                                              payload.start_date)
    if refusal:
        raise HTTPException(status.HTTP_409_CONFLICT, refusal)

    active = (
        db.query(SynchronizationEnrollment)
        .filter(
            SynchronizationEnrollment.recipient_id == payload.recipient_id,
            SynchronizationEnrollment.organization_id == current_user.organization_id,
            SynchronizationEnrollment.status == "Active",
        )
        .first()
    )
    if active:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Recipient is already on an active enrollment (id {active.enrollment_id}); "
            "complete or withdraw it first",
        )

    enrollment = SynchronizationEnrollment(
        organization_id=current_user.organization_id, status="Active", **payload.model_dump()
    )
    db.add(enrollment)
    db.commit()
    db.refresh(enrollment)
    return _schedule_response(db, enrollment, current_user.organization_id)


@router.patch("/enrollments/{enrollment_id}", response_model=EnrollmentScheduleResponse)
def update_enrollment(
    enrollment_id: int,
    payload: EnrollmentUpdate,
    reason: str | None = CORRECTION_REASON,
    version: int | None = EXPECTED_VERSION,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    enrollment = _owned_enrollment(db, enrollment_id, current_user.organization_id)
    check_version(db, enrollment, version)
    values = checked_changes(enrollment, payload, EnrollmentCreate)
    if "status" in values or "withdrawn_reason" in values:
        raise HTTPException(422, "A cycle ends with its outcome (POST /vet/enrollments/{id}/end, FR4.29), "
                                 "not by setting its status.")
    if values.get("transfer_id") is not None:
        _owned_transfer(db, values["transfer_id"], current_user.organization_id)
    if values.get("status") == "Withdrawn" and not (
        values.get("withdrawn_reason") or enrollment.withdrawn_reason
    ):
        raise HTTPException(422, "withdrawn_reason is required when withdrawing an enrollment")
    note_corrections(db, enrollment, values, reason, current_user)
    for field, value in values.items():
        setattr(enrollment, field, value)
    db.commit()
    db.refresh(enrollment)
    return _schedule_response(db, enrollment, current_user.organization_id)


@router.get("/enrollments/{enrollment_id}", response_model=EnrollmentScheduleResponse)
def get_enrollment(
    enrollment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enrollment = _owned_enrollment(db, enrollment_id, current_user.organization_id)
    return _schedule_response(db, enrollment, current_user.organization_id)


@router.get("/schedule", response_model=list[EnrollmentScheduleResponse])
def schedule_board(
    status_filter: str | None = Query(None, alias="status"),
    overdue_only: bool = Query(False),
    due_within_days: int | None = Query(None, ge=0, le=90),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Every enrollment with its derived schedule.

    Defaults to active enrollments, which is what a vet planning the day
    needs; pass ``status`` to see completed or withdrawn ones.
    """
    query = (
        db.query(SynchronizationEnrollment)
        .options(
            joinedload(SynchronizationEnrollment.recipient),
            joinedload(SynchronizationEnrollment.protocol),
            joinedload(SynchronizationEnrollment.logs),
        )
        .filter(SynchronizationEnrollment.organization_id == current_user.organization_id)
        .filter(SynchronizationEnrollment.status == (status_filter or "Active"))
    )

    steps_by_protocol = _steps_by_protocol(db, current_user.organization_id)
    rows = query.all()
    by_id = {e.enrollment_id: e for e in rows}
    schedules = [build_schedule(e, steps_by_protocol.get(e.protocol_id, [])) for e in rows]

    if overdue_only:
        schedules = [s for s in schedules if s.overdue_count > 0]
    if due_within_days is not None:
        schedules = [
            s
            for s in schedules
            if s.next_step is not None and s.next_step.days_from_today <= due_within_days
        ]

    # Soonest action first; enrollments with nothing pending sort last.
    schedules.sort(
        key=lambda s: (
            0 if s.overdue_count else 1,
            s.next_step.days_from_today if s.next_step else 10**6,
        )
    )
    return [EnrollmentScheduleResponse(**asdict(s), version=by_id[s.enrollment_id].version,
                                       **_outcome(by_id[s.enrollment_id])) for s in schedules]


@router.get("/board", response_model=VetBoardResponse)
def vet_board(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The counts a veterinarian opens the day with.

    Each count carries the query it came from, so a number can be checked
    rather than trusted.
    """
    org_id = current_user.organization_id
    today = date.today()

    enrollments = (
        db.query(SynchronizationEnrollment)
        .options(
            joinedload(SynchronizationEnrollment.recipient),
            joinedload(SynchronizationEnrollment.protocol),
            joinedload(SynchronizationEnrollment.logs),
        )
        .filter(
            SynchronizationEnrollment.organization_id == org_id,
            SynchronizationEnrollment.status == "Active",
        )
        .all()
    )
    steps_by_protocol = _steps_by_protocol(db, org_id)
    schedules = [
        build_schedule(e, steps_by_protocol.get(e.protocol_id, []), today) for e in enrollments
    ]

    in_sync = len(schedules)
    overdue = sum(1 for s in schedules if s.overdue_count)
    due_today = sum(
        1 for s in schedules if s.next_step is not None and s.next_step.days_from_today == 0
    )
    transfer_due_today = sum(1 for s in schedules if s.transfer_due_date == today)
    unschedulable = [s for s in schedules if not s.has_schedule]

    evaluated_ids = {
        row[0]
        for row in db.query(RecipientEvaluation.recipient_id)
        .filter(RecipientEvaluation.organization_id == org_id)
        .all()
    }
    awaiting_evaluation = sum(
        1
        for s in schedules
        if s.transfer_due_date is not None
        and s.transfer_due_date >= today
        and s.recipient_id not in evaluated_ids
    )

    eligible = (
        db.query(RecipientEvaluation)
        .filter(
            RecipientEvaluation.organization_id == org_id,
            RecipientEvaluation.eligibility.in_(("Excellent", "Acceptable")),
            RecipientEvaluation.transfer_id.is_(None),
        )
        .count()
    )

    transfers_today = (
        db.query(ETTransfer)
        .filter(ETTransfer.organization_id == org_id, ETTransfer.et_date == today)
        .count()
    )

    pd_due = (
        db.query(ETTransfer)
        .outerjoin(PregnancyCheck, PregnancyCheck.transfer_id == ETTransfer.transfer_id)
        .filter(
            ETTransfer.organization_id == org_id,
            ETTransfer.et_date.isnot(None),
            ETTransfer.et_date <= today - timedelta(days=28),
            ETTransfer.et_date >= today - timedelta(days=120),
            PregnancyCheck.check_id.is_(None),
        )
        .count()
    )

    counts = [
        BoardCount(
            key="in_synchronization",
            label="Recipients in synchronization",
            count=in_sync,
            basis="Active synchronization enrollments",
        ),
        BoardCount(
            key="steps_overdue",
            label="Enrollments with an overdue step",
            count=overdue,
            basis="Active enrollments with a step due before today and no treatment logged",
        ),
        BoardCount(
            key="steps_due_today",
            label="Treatments due today",
            count=due_today,
            basis="Active enrollments whose next unlogged step falls on today",
        ),
        BoardCount(
            key="awaiting_cl_evaluation",
            label="Awaiting CL evaluation",
            count=awaiting_evaluation,
            is_estimated=True,
            basis=(
                "Active enrollments with a transfer day still ahead and no recorded evaluation "
                "for that recipient — approximate, since an evaluation is not tied to an enrollment"
            ),
        ),
        BoardCount(
            key="eligible_for_et",
            label="Eligible for ET",
            count=eligible,
            basis="Evaluations graded Excellent or Acceptable that are not yet linked to a transfer",
        ),
        BoardCount(
            key="transfer_day_today",
            label="Scheduled transfer day today",
            count=transfer_due_today,
            basis="Active enrollments whose transfer-day step falls on today",
        ),
        BoardCount(
            key="transfers_recorded_today",
            label="Transfers recorded today",
            count=transfers_today,
            basis="et_transfers dated today",
        ),
        BoardCount(
            key="pregnancy_diagnosis_due",
            label="Pregnancy diagnosis due",
            count=pd_due,
            basis="Transfers 28-120 days old with no pregnancy check recorded",
        ),
    ]

    return VetBoardResponse(
        as_of=today,
        counts=counts,
        protocols_without_steps=sorted({s.protocol_name for s in unschedulable if s.protocol_name}),
        note=(
            "Counts are derived from enrollments, evaluations and transfers as they stand now. "
            + (
                f"{len(unschedulable)} active enrollment(s) are on protocols with no step "
                "template, so no treatment can be scheduled for them until one is defined."
                if unschedulable
                else "Every active enrollment is on a protocol with a defined schedule."
            )
        ),
    )


@router.post(
    "/enrollments/{enrollment_id}/treatments",
    response_model=EnrollmentScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
def log_treatment(
    enrollment_id: int,
    payload: TreatmentLogCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*ET_WRITE_ROLES)),
):
    """Record that a scheduled step was administered, and return the new schedule.

    Returning the whole schedule rather than the log row is deliberate: the
    caller's next question is always "what is due now?", and recomputing it
    here avoids a second request that could observe a different day.

    The drug and dose default to the template's, so the common case — the
    treatment was given as specified — needs only the step and the date. A
    substitution is recorded by passing them explicitly.
    """
    enrollment = _owned_enrollment(db, enrollment_id, current_user.organization_id)
    step = _owned_step(db, payload.step_id, current_user.organization_id)
    if step.protocol_id != enrollment.protocol_id:
        raise HTTPException(
            422, "That step belongs to a different protocol than this enrollment"
        )

    existing = (
        db.query(ProtocolLog)
        .filter(ProtocolLog.enrollment_id == enrollment_id, ProtocolLog.step_id == payload.step_id)
        .first()
    )
    if existing:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This step is already recorded for this enrollment",
        )

    db.add(
        ProtocolLog(
            organization_id=current_user.organization_id,
            enrollment_id=enrollment_id,
            step_id=payload.step_id,
            protocol_id=enrollment.protocol_id,
            transfer_id=enrollment.transfer_id,
            step_name=step.step_name,
            step_date=payload.step_date,
            drug_name=payload.drug_name or step.drug_name,
            dosage=payload.dosage or step.dosage,
            notes=payload.notes,
        )
    )
    db.commit()
    db.refresh(enrollment)
    return _schedule_response(db, enrollment, current_user.organization_id)


# ── The veterinarian's worklist (FR4.12, FR4.21; demo critical path step 10, DEC-107) ──────────────

@router.get("/worklist", response_model=WorklistResponse)
def vet_worklist(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> dict:
    """What is due, from the records: treatment steps, transfer days, pregnancy checks (first, recheck, second) and,
    for the roles that read them, inseminations awaiting a check. The rules are in app/services/worklist.py."""
    from app.api import inseminations as ai
    from app.models.insemination import InseminationCycle
    from sqlalchemy.orm import selectinload

    org_id, today = current_user.organization_id, date.today()
    treatments, transfer_days = worklist.schedules(db, org_id, today)
    cycles_due = None
    if current_user.role in ai.READ_ROLES:
        cycles = (db.query(InseminationCycle).options(selectinload(InseminationCycle.checks))
                  .filter(InseminationCycle.organization_id == org_id, InseminationCycle.decision == "Inseminated").all())
        names = ai._names(db, cycles)
        outs = [ai._out(c, names, today) for c in cycles]
        cycles_due = sorted((o.model_dump() for o in outs if o.status in ("Awaiting check", "Recheck") and o.due),
                            key=lambda o: (not o["overdue"], -(o["days_since"] or 0)))
    steps_due = worklist.insemination_steps(db, org_id, today) if current_user.role in ai.READ_ROLES else None
    return {
        "today": today,
        "insemination_steps": steps_due,
        "windows": {"first_check_from": worklist.FIRST_CHECK_FROM, "first_check_until": worklist.FIRST_CHECK_UNTIL,
                    "recheck_overdue_after": worklist.RECHECK_OVERDUE, "insemination_check_due": ai.CHECK_DUE_DAYS,
                    "insemination_check_overdue": ai.CHECK_OVERDUE_DAYS, "treatment_days_ahead": worklist.TREATMENT_AHEAD,
                    "old_after_days": worklist.OLD_AFTER_DAYS},
        "treatments": treatments,
        "transfer_days": transfer_days,
        "checks": worklist.transfer_checks(db, org_id, today),
        "inseminations": cycles_due,
        "orders_to_start": order_start.due(db, org_id, today, current_user),  # DEC-173
        "order_steps": order_handoffs.for_worklist(db, org_id, today, current_user),  # DEC-174
        "planned_transfers": [_plan_response(db, p, today) for p in (
            db.query(PlannedTransfer).options(joinedload(PlannedTransfer.embryo), joinedload(PlannedTransfer.recipient))
            .filter(PlannedTransfer.organization_id == org_id, PlannedTransfer.status == "Planned")
            .order_by(PlannedTransfer.planned_date, PlannedTransfer.planned_id).all())],
    }


class CloseOld(BaseModel):
    """DEC-206 (#18): old overdue treatment steps closed together: their cycles ended with one reason."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    reason: Written = Field(min_length=3, max_length=500)
    enrollment_ids: list[int] = Field(default_factory=list, max_length=500)
    cycle_ids: list[int] = Field(default_factory=list, max_length=500)
    enrollment_outcome: Literal["Not transferred", "Cancelled"] = "Not transferred"


@router.post("/worklist/close-old")
def close_old_steps(payload: CloseOld, db: Session = Depends(get_db),
                    current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> dict:
    """End the synchronization cycles and stop the insemination protocols whose steps are long overdue, each with the
    reason given, as one at a time would (FR4.29, FR4.33). One that cannot end is refused by itself, with why."""
    from app.models.insemination import InseminationCycle

    reason, org = payload.reason.strip(), current_user.organization_id
    if len(reason) < 3:
        raise HTTPException(422, "Give the reason these steps are closed.")
    if not payload.enrollment_ids and not payload.cycle_ids:
        raise HTTPException(422, "Choose at least one step to close.")
    closed, refused = {"enrollments": 0, "cycles": 0}, []
    for enrollment_id in dict.fromkeys(payload.enrollment_ids):
        try:
            field_rules.end_cycle(db, current_user, _owned_enrollment(db, enrollment_id, org),
                                  payload.enrollment_outcome, reason, date.today())
            closed["enrollments"] += 1
        except HTTPException as error:
            refused.append({"kind": "enrollment", "id": enrollment_id, "message": str(error.detail)})
    for cycle_id in dict.fromkeys(payload.cycle_ids):
        cycle = db.query(InseminationCycle).filter(InseminationCycle.cycle_id == cycle_id,
                                                   InseminationCycle.organization_id == org).first()
        if cycle is None or cycle.decision != protocol_rules.OPEN_DECISION:
            refused.append({"kind": "cycle", "id": cycle_id,
                            "message": "Not found" if cycle is None else f"Its decision is already {cycle.decision}"})
            continue
        cycle.decision, cycle.decision_reason = "Protocol stopped", reason
        closed["cycles"] += 1
    db.commit()
    return {"closed_enrollments": closed["enrollments"], "closed_cycles": closed["cycles"], "refused": refused}


# ── Planned transfers and the cycle's outcome (FR4.19, FR4.29; migration 035; DEC-107 step 11) ─────────────

def _plan_response(db: Session, plan, today: date) -> dict:
    embryo, recipient = plan.embryo, plan.recipient
    described = " · ".join(p for p in (
        f"stage {embryo.stage}" if embryo and embryo.stage else None, f"grade {embryo.grade}" if embryo and embryo.grade else None,
        embryo.fresh_or_frozen if embryo else None) if p) or "stage and grade not recorded"
    return {
        "planned_id": plan.planned_id, "recipient_id": plan.recipient_id,
        "recipient_tag": recipient.tag_id if recipient else None, "embryo_id": plan.embryo_id,
        "embryo": described, "embryo_status": embryo.status if embryo else None, "planned_date": plan.planned_date,
        "enrollment_id": plan.enrollment_id, "status": plan.status,
        "state": field_rules.plan_state(plan, today) if plan.status == "Planned" else None,
        "recipient_gone": field_rules.recipient_gone(plan),  # DEC-186
        "cancel_reason": plan.cancel_reason, "embryo_fate": plan.embryo_fate, "transfer_id": plan.transfer_id,
        "notes": plan.notes, "created_at": plan.created_at, "ended_at": plan.ended_at, "version": plan.version,
        "order_code": order_recipients.order_code_of_line(db, embryo.order_line_id) if embryo else None,  # DEC-184
    }


def _owned_plan(db: Session, planned_id: int, org_id: int):
    plan = db.query(PlannedTransfer).filter(PlannedTransfer.planned_id == planned_id,
                                            PlannedTransfer.organization_id == org_id).first()
    if plan is None:
        raise HTTPException(404, "Planned transfer not found")
    return plan


@router.get("/planned-transfers", response_model=list[PlannedTransferResponse])
def list_planned_transfers(plan_status: Optional[Literal["Planned", "Done", "Cancelled"]] = Query("Planned", alias="status"),
                           db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[dict]:
    """Planned transfers, open ones by default, soonest first (FR4.19)."""
    plans = (db.query(PlannedTransfer)
             .options(joinedload(PlannedTransfer.embryo), joinedload(PlannedTransfer.recipient))
             .filter(PlannedTransfer.organization_id == current_user.organization_id,
                     PlannedTransfer.status == plan_status)
             .order_by(PlannedTransfer.planned_date, PlannedTransfer.planned_id).all())
    today = date.today()
    return [_plan_response(db, p, today) for p in plans]


@router.post("/planned-transfers", response_model=PlannedTransferResponse, status_code=status.HTTP_201_CREATED)
def create_planned_transfer(payload: PlannedTransferCreate, db: Session = Depends(get_db),
                            current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> dict:
    """Reserve an embryo for a recipient's transfer on a date (FR4.19): one plan per embryo and per recipient."""
    plan = field_rules.plan_transfer(db, current_user, payload.recipient_id, payload.embryo_id, payload.planned_date,
                                     payload.enrollment_id, payload.notes)
    db.commit()
    db.refresh(plan)
    return _plan_response(db, plan, date.today())


@router.post("/planned-transfers/{planned_id}/cancel", response_model=PlannedTransferResponse)
def cancel_planned_transfer(planned_id: int, payload: PlannedTransferCancel, version: int | None = EXPECTED_VERSION,
                            db: Session = Depends(get_db),
                            current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> dict:
    """Cancel a plan with the reason and the embryo's fate: returned to stock or discarded (FR4.19, §3.12.3)."""
    plan = _owned_plan(db, planned_id, current_user.organization_id)
    check_version(db, plan, version)
    field_rules.cancel_plan(db, current_user, plan, payload.reason.strip(), payload.embryo_fate)
    db.commit()
    db.refresh(plan)
    return _plan_response(db, plan, date.today())


@router.post("/enrollments/{enrollment_id}/end", response_model=EnrollmentScheduleResponse)
def end_enrollment(enrollment_id: int, payload: CycleEnd, version: int | None = EXPECTED_VERSION,
                   db: Session = Depends(get_db), current_user: User = Depends(require_role(*ET_WRITE_ROLES))):
    """End a treatment cycle Inseminated, Not transferred or Cancelled, with the reason (FR4.29). Transferred is set
    when the recipient's transfer is saved. A finished cycle is not reopened."""
    enrollment = _owned_enrollment(db, enrollment_id, current_user.organization_id)
    check_version(db, enrollment, version)
    field_rules.end_cycle(db, current_user, enrollment, payload.outcome, payload.reason, payload.ended_on)
    db.commit()
    db.refresh(enrollment)
    return _schedule_response(db, enrollment, current_user.organization_id)
