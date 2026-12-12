"""Analytics input from the organization's own transfer records in PostgreSQL.

/analytics/* used to serve JSON files built from docs/dataset/ovulite_cleaned_et_data.csv: one 482-row export,
shown alike to every organization, including its donor tags. It now runs the same analytics (ml/analytics) over the
signed-in user's organization's transfers, in memory, the way QC does (app/services/qc_data.py). Nothing is read
from or written to the artifact files.

Outcomes keep their meaning: `pregnant` is 1 for Pregnant, 0 for Open, and missing for a transfer with no result
yet or a Recheck, so rates are pregnant over transfers with a result, as on the dashboard. A value that is not
recorded stays missing; an average with no data is null, never 0.
"""

import math
import threading
import time
from types import SimpleNamespace

import pandas as pd
from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.models import Donor, Embryo, ETTransfer, Protocol, Recipient, RecordCorrection, Sire, Technician
from app.services import outcome_counts
from app.services.pregnancy_results import OPEN, PREGNANT, normalize_pregnancy_result

# A run fits two small models (protocol regression and importance), and the Analytics page asks several endpoints at
# once. Results are reused per organization until its records change (see _fingerprint), and at most _CACHE_SECONDS.
_CACHE_SECONDS = 600
_cache: dict[int, tuple[tuple, float, dict]] = {}
_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()

_OUTCOME = {PREGNANT: 1.0, OPEN: 0.0}
_COLUMNS = ["transfer_id", "et_number", "et_date", "embryo_id", "cl_measure_mm", "cl_side", "bc_score", "heat_day",
            "technician_name", "protocol_name", "recipient_tag", "donor_tag", "donor_breed", "sire_name",
            "fresh_or_frozen", "embryo_stage", "embryo_grade", "pc1_result", "pregnant"]


def _number(value):
    return float(value) if value is not None else None


def organization_analytics_records(db: Session, organization_id: int) -> list[dict]:
    """One record per transfer of this organization. Every join is held to the same organization."""
    def own(model, key, value):
        return and_(key == value, model.organization_id == organization_id)

    rows = (
        db.query(ETTransfer, Embryo, Donor, Sire, Recipient, Technician, Protocol)
        .outerjoin(Embryo, own(Embryo, Embryo.embryo_id, ETTransfer.embryo_id))
        .outerjoin(Donor, own(Donor, Donor.donor_id, Embryo.donor_id))
        .outerjoin(Sire, own(Sire, Sire.sire_id, Embryo.sire_id))
        .outerjoin(Recipient, own(Recipient, Recipient.recipient_id, ETTransfer.recipient_id))
        .outerjoin(Technician, own(Technician, Technician.technician_id, ETTransfer.technician_id))
        .outerjoin(Protocol, own(Protocol, Protocol.protocol_id, ETTransfer.protocol_id))
        .filter(ETTransfer.organization_id == organization_id)
        .order_by(ETTransfer.transfer_id)
        .all()
    )
    records = []
    for t, embryo, donor, sire, recipient, technician, protocol in rows:
        result = normalize_pregnancy_result(t.pc1_result)
        records.append({
            "transfer_id": t.transfer_id,
            "et_number": t.et_number,
            "et_date": t.et_date,
            "embryo_id": t.embryo_id,
            "cl_measure_mm": _number(t.cl_measure_mm),
            "cl_side": t.cl_side,
            "bc_score": _number(t.bc_score),
            "heat_day": t.heat_day,
            "technician_name": technician.name if technician else None,
            "protocol_name": protocol.name if protocol else None,
            "recipient_tag": recipient.tag_id if recipient else None,
            "donor_tag": donor.tag_id if donor else None,
            "donor_breed": donor.breed if donor else None,
            "sire_name": sire.name if sire else None,
            "fresh_or_frozen": embryo.fresh_or_frozen if embryo else None,
            "embryo_stage": embryo.stage if embryo else None,
            "embryo_grade": embryo.grade if embryo else None,
            "pc1_result": result,
            "pregnant": _OUTCOME.get(result),
            # FR4.20: lost to follow-up is not a result; counted apart (not a column of the analytics frame).
            "lost_to_follow_up": t.follow_up_lost_on is not None,
            "follow_up_lost_reason": t.follow_up_lost_reason,  # Failed: embryo not deposited (DEC-186)
        })
    return records


def _frame(records: list[dict]) -> pd.DataFrame:
    frame = pd.DataFrame(records, columns=_COLUMNS)
    # ISO date strings, as the CSV pipeline had them: the analytics report first and last dates as text.
    frame["et_date"] = pd.to_datetime(frame["et_date"], errors="coerce").dt.strftime("%Y-%m-%d")
    for column in ("cl_measure_mm", "bc_score", "heat_day", "pregnant"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame


def _fingerprint(db: Session, organization_id: int) -> tuple:
    """Changes whenever a record the analytics read is added, removed or edited."""
    def stats(*columns, model):
        return tuple(db.query(*columns).filter(model.organization_id == organization_id).one())

    return (
        stats(func.count(ETTransfer.transfer_id), func.max(ETTransfer.transfer_id), func.max(ETTransfer.updated_at),
              model=ETTransfer),
        stats(func.count(Embryo.embryo_id), func.max(Embryo.updated_at), model=Embryo),
        stats(func.count(Donor.donor_id), func.max(Donor.updated_at), model=Donor),
        stats(func.count(Sire.sire_id), func.max(Sire.updated_at), model=Sire),
        stats(func.count(Recipient.recipient_id), func.max(Recipient.updated_at), model=Recipient),
        stats(func.count(Technician.technician_id), func.max(Technician.technician_id), model=Technician),
        stats(func.count(Protocol.protocol_id), func.max(Protocol.protocol_id), model=Protocol),
        # Every correction (FR2.46, migration 027): the figures follow it even when the record's update time cannot
        # show the change (a clock counting whole seconds, as SQLite's does, gives the same time twice).
        stats(func.count(RecordCorrection.correction_id), func.max(RecordCorrection.correction_id),
              model=RecordCorrection),
    )


def run_organization_analytics(db: Session, organization_id: int, *, fresh: bool = False) -> dict:
    """Every /analytics result for this organization's records, keyed as ml.analytics.compute_analytics returns them.

    The result is reused while the records are unchanged; fresh=True recomputes.
    """
    with _locks_guard:
        lock = _locks.setdefault(organization_id, threading.Lock())
    with lock:  # requests arriving together compute once
        key = _fingerprint(db, organization_id)
        hit = _cache.get(organization_id)
        if not fresh and hit and hit[0] == key and time.monotonic() - hit[1] < _CACHE_SECONDS:
            return hit[2]
        result = _compute(db, organization_id)
        _cache[organization_id] = (key, time.monotonic(), result)
        return result


def _missing_as_null(value):
    """pandas reports an unrecorded value (a donor with no breed, a group with no CL) as NaN; the API says null."""
    if isinstance(value, dict):
        return {key: _missing_as_null(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_missing_as_null(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _compute(db: Session, organization_id: int) -> dict:
    from ml.analytics.run_analytics import compute_analytics
    from app.services.trend_periods import PC1_RESULTS_ARRIVE_WITHIN_DAYS

    records = organization_analytics_records(db, organization_id)
    frame = _frame(records)
    if frame.empty:
        return {"empty": True}
    result = compute_analytics(frame, results_arrive_within_days=PC1_RESULTS_ARRIVE_WITHIN_DAYS)
    # SRS FR7.23, FR4.20 (Phase 4e): the rate is named, and what its denominator leaves out is counted apart.
    counts = outcome_counts.first_check(SimpleNamespace(pc1_result=r["pc1_result"],
                                                        follow_up_lost_on=True if r["lost_to_follow_up"] else None,
                                                        follow_up_lost_reason=r.get("follow_up_lost_reason"))
                                        for r in records)
    result["kpis"].update(rate_name=counts["rate_name"], recheck=counts["recheck"], awaiting=counts["awaiting"],
                          lost_to_follow_up=counts["lost_to_follow_up"], failed_transfer=counts["failed_transfer"])
    available, transferred = embryo_use(db, organization_id)
    result["kpis"].update(embryos_available=available, embryos_transferred=transferred,
                          embryo_utilization=round(transferred / available, 4) if available else None)
    return _missing_as_null(result)


# An embryo was available for transfer once the lab released it: Transferable, Frozen, Assigned, or since transferred.
# In Culture and Discarded embryos never were.
AVAILABLE_EMBRYO_STATUSES = ("Transferable", "Frozen", "Assigned", "Transferred")


def embryo_use(db: Session, organization_id: int) -> tuple[int, int]:
    """(embryos available, embryos transferred) for SRS FR7.1's embryo utilization, from the embryo records."""
    counts = dict(
        db.query(Embryo.status, func.count(Embryo.embryo_id))
        .filter(Embryo.organization_id == organization_id, Embryo.status.in_(AVAILABLE_EMBRYO_STATUSES))
        .group_by(Embryo.status)
        .all()
    )
    return int(sum(counts.values())), int(counts.get("Transferred", 0))
