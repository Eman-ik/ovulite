"""Corrections with a reason (migration 027, DEC-99; SRS FR2.46, AT-35).

Changing what a clinical record already says about a key field needs a reason, and each such change is kept with its
old and new value (``record_corrections``). The key fields are found from the columns, the same way for every
clinical table, so a column added later is covered without a list to update:

* a date (a ``Date`` column; created, updated and voided times are ``DateTime`` and are not recorded facts);
* a link to an animal or to the record it came from: donor, sire, recipient, embryo, transfer, OPU session, IVF or IVM
  batch, synchronization enrollment (not technicians, protocols, sites, clients or users);
* an outcome: the first and second check results, a check's result, a calving's outcome and calf sex, fetal sexing;
* the ET number, the case's identifier.

Filling a field that was empty records something new and needs no reason. Measurements, statuses and notes are not key
fields: they are edited as before. A corrected first-check result reaches the predictions that had recorded the old
one (FR5.13). Analytics and QC see the change because their caches also watch ``record_corrections``: a record's
update time alone can miss it when two writes fall in the same second of a coarse clock.
"""
from datetime import date, datetime, timezone
from functools import lru_cache
from typing import Any, Optional

from fastapi import HTTPException, Query
from sqlalchemy import Date, DateTime, Table

from app.services.audit import AUDITED_TABLES

CORRECTION_REASON = Query(None, max_length=500,
                          description="Why a recorded date, outcome, animal link or ET number is changed (SRS FR2.46).")
REASON_REQUIRED = "correction_reason_required"

LINKED_RECORDS = {"donors", "sires", "recipients", "embryos", "et_transfers", "opu_sessions", "ivf_batches",
                  "ivm_batches", "synchronization_enrollments"}
OUTCOMES = {"pc1_result", "pc2_result", "result", "outcome", "calf_sex", "fetal_sexing"}
IDENTIFIERS = {"et_number"}
RESOLVED_OUTCOMES = ("Pregnant", "Open")
RECORD_TYPES = {**AUDITED_TABLES, "predictions": "prediction"}


@lru_cache(maxsize=None)
def _key_fields(table: Table) -> frozenset[str]:
    keys = set()
    for column in table.columns:
        if isinstance(column.type, Date) and not isinstance(column.type, DateTime):
            keys.add(column.name)
        elif any(fk.column.table.name in LINKED_RECORDS for fk in column.foreign_keys):
            keys.add(column.name)
        elif column.name in OUTCOMES or column.name in IDENTIFIERS:
            keys.add(column.name)
    return frozenset(keys)


def key_fields(model) -> frozenset[str]:
    """The key fields of a clinical model (a class or an instance)."""
    return _key_fields(model.__table__)


def as_text(value: Any) -> Optional[str]:
    """A recorded value as the correction keeps it: ISO dates, plain numbers and words, NULL for empty."""
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value)
    return str(value)


def _label(field: str) -> str:
    return field.removesuffix("_id").replace("_", " ").replace("pc1", "first check").replace("pc2", "second check")


def _primary_key(record) -> int:
    return getattr(record, record.__table__.primary_key.columns.values()[0].name)


def _case_of(record) -> Optional[int]:
    return record.transfer_id if hasattr(record, "transfer_id") else None


def note_corrections(db, record, changes: dict, reason: Optional[str], user,
                     also: Optional[dict[str, tuple[Any, Any]]] = None) -> list:
    """Refuse (422) a change of a recorded key field without a reason; keep one correction per field changed.

    `changes` are the fields the update sets, read before they are applied. `also` names further key fields that are not
    columns (an OPU session's donors) as {field: (old, new)}. Returns the corrections added to the session.
    """
    from app.models.record_correction import RecordCorrection

    keys = key_fields(record)
    corrected = [(field, getattr(record, field), value) for field, value in changes.items()
                 if field in keys and getattr(record, field) is not None
                 and as_text(getattr(record, field)) != as_text(value)]
    corrected += [(field, old, new) for field, (old, new) in (also or {}).items()
                  if old not in (None, [], ()) and as_text(old) != as_text(new)]
    if not corrected:
        return []
    reason = (reason or "").strip()
    if len(reason) < 3:
        # A link to another organization's record, or to none, is refused as such before a reason is asked for.
        from app.services.tenancy import check_values
        check_values(db, record, changes)
        names = ", ".join(_label(field) for field, _, _ in corrected)
        raise HTTPException(422, detail={
            "code": REASON_REQUIRED, "fields": [field for field, _, _ in corrected],
            "message": f"This changes what is recorded ({names}). Give the reason for the correction (SRS FR2.46).",
        })
    rows = [RecordCorrection(organization_id=record.organization_id, record_type=RECORD_TYPES[record.__tablename__],
                             record_id=_primary_key(record), transfer_id=_case_of(record), field=field,
                             old_value=as_text(old), new_value=as_text(new), reason=reason,
                             corrected_by_user_id=user.user_id)
            for field, old, new in corrected]
    db.add_all(rows)
    return rows


def follow_outcome(db, transfer, before: Optional[str], reason: Optional[str], user) -> int:
    """A corrected first-check result reaches the predictions that had recorded the old one (SRS FR2.46, FR5.13).

    Only a result that was recorded and has changed counts; a prediction with no outcome recorded is left to be recorded
    by hand. Each prediction changed is kept as a correction too. Returns how many changed.
    """
    from app.models.prediction import Prediction
    from app.models.record_correction import RecordCorrection

    after = transfer.pc1_result
    if before is None or after == before:
        return 0
    outcome = after if after in RESOLVED_OUTCOMES else None
    changed = 0
    for prediction in db.query(Prediction).filter(Prediction.transfer_id == transfer.transfer_id,
                                                  Prediction.organization_id == transfer.organization_id,
                                                  Prediction.actual_outcome.isnot(None)):
        if prediction.actual_outcome == outcome:
            continue
        db.add(RecordCorrection(organization_id=transfer.organization_id, record_type="prediction",
                                record_id=prediction.prediction_id, transfer_id=transfer.transfer_id,
                                field="actual_outcome", old_value=prediction.actual_outcome, new_value=outcome,
                                reason=f"The first-check result was corrected: {(reason or '').strip()}",
                                corrected_by_user_id=user.user_id))
        prediction.actual_outcome = outcome
        prediction.actual_outcome_recorded_at = datetime.now(timezone.utc)
        changed += 1
    if changed:
        from app.services import retrain_requests
        retrain_requests.consider_quietly(db, transfer.organization_id)  # SRS FR5.15
    return changed


def correction_rows(db, query) -> list[dict]:
    """The corrections a query selects, newest first, with who made each (moved from api/corrections.py, Phase 5b)."""
    from app.models.record_correction import RecordCorrection
    from app.models.user import User

    rows = query.order_by(RecordCorrection.corrected_at.desc(), RecordCorrection.correction_id.desc()).limit(200).all()
    names = dict(db.query(User.user_id, User.username).filter(
        User.user_id.in_({row.corrected_by_user_id for row in rows if row.corrected_by_user_id})).all()) if rows else {}
    return [{"correction_id": row.correction_id, "record_type": row.record_type, "record_id": row.record_id,
             "transfer_id": row.transfer_id, "field": row.field, "old_value": row.old_value, "new_value": row.new_value,
             "reason": row.reason, "corrected_by": names.get(row.corrected_by_user_id),
             "corrected_at": row.corrected_at} for row in rows]
