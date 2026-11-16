"""QC input from the organization's own transfer records in PostgreSQL.

QC used to read docs/dataset/ovulite_cleaned_et_data.csv: one 482-row export, shown alike to every organization.
It now reads the signed-in user's organization's transfers and runs them through the same features, Isolation
Forest and control charts (ml/qc), in memory. A value that is not recorded stays missing, so an average with no
data is null, never 0.
"""

import threading
import time

from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.models import Donor, Embryo, ETTransfer, Protocol, RecordCorrection, Technician

# One run fits a 200-tree Isolation Forest (about a second), and the QC page asks four endpoints at once. Results
# are reused per organization until its records change (see _fingerprint), and at most for _CACHE_SECONDS.
_CACHE_SECONDS = 600
_cache: dict[int, tuple[tuple, float, dict]] = {}
_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


def _number(value):
    return float(value) if value is not None else None


def organization_qc_records(db: Session, organization_id: int) -> list[dict]:
    """One record per transfer of this organization, named as ml.qc.features.frame_from_records expects."""
    rows = (
        db.query(ETTransfer, Embryo, Donor, Technician, Protocol)
        .outerjoin(Embryo, and_(Embryo.embryo_id == ETTransfer.embryo_id, Embryo.organization_id == organization_id))
        .outerjoin(Donor, and_(Donor.donor_id == Embryo.donor_id, Donor.organization_id == organization_id))
        .outerjoin(Technician, and_(Technician.technician_id == ETTransfer.technician_id,
                                    Technician.organization_id == organization_id))
        .outerjoin(Protocol, and_(Protocol.protocol_id == ETTransfer.protocol_id,
                                  Protocol.organization_id == organization_id))
        .filter(ETTransfer.organization_id == organization_id)
        .order_by(ETTransfer.transfer_id)
        .all()
    )
    return [{
        "et_number": t.et_number,
        "et_date": t.et_date,
        "technician_name": technician.name if technician else None,
        "protocol_name": protocol.name if protocol else None,
        "donor_breed": donor.breed if donor else None,
        "fresh_or_frozen": embryo.fresh_or_frozen if embryo else None,
        "customer_id": t.customer_id,
        "cl_side": t.cl_side,
        "embryo_stage": embryo.stage if embryo else None,
        "embryo_grade": embryo.grade if embryo else None,
        "cl_measure_mm": _number(t.cl_measure_mm),
        "bc_score": _number(t.bc_score),
        "heat_day": t.heat_day,
        "pc1_result": t.pc1_result,
    } for t, embryo, donor, technician, protocol in rows]


def _fingerprint(db: Session, organization_id: int) -> tuple:
    """Changes whenever a record QC reads is added, removed or edited."""
    def stats(*columns, model):
        return tuple(db.query(*columns).filter(model.organization_id == organization_id).one())

    return (
        stats(func.count(ETTransfer.transfer_id), func.max(ETTransfer.transfer_id), func.max(ETTransfer.updated_at),
              model=ETTransfer),
        stats(func.count(Embryo.embryo_id), func.max(Embryo.updated_at), model=Embryo),
        stats(func.count(Technician.technician_id), func.max(Technician.technician_id), model=Technician),
        stats(func.count(Protocol.protocol_id), func.max(Protocol.protocol_id), model=Protocol),
        # Every correction (FR2.46, migration 027), whatever the clock's resolution (see analytics_data._fingerprint).
        stats(func.count(RecordCorrection.correction_id), func.max(RecordCorrection.correction_id),
              model=RecordCorrection),
    )


def run_organization_qc(db: Session, organization_id: int, *, with_synthetic: bool = False,
                        fresh: bool = False) -> dict:
    """The QC pipeline over this organization's records. Nothing is written to disk.

    The result is reused while the records are unchanged; fresh=True recomputes. with_synthetic runs the detector's
    self-test: synthetic anomalies are added to a copy of the records to check that they are found. That result is
    returned to the caller only and never cached, so QC pages always show real records.
    """
    if with_synthetic:
        return _compute(db, organization_id, with_synthetic=True)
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


def _compute(db: Session, organization_id: int, *, with_synthetic: bool = False) -> dict:
    from ml.qc.features import frame_from_records
    from ml.qc.run_pipeline import run_qc_pipeline

    frame = frame_from_records(organization_qc_records(db, organization_id))
    result = run_qc_pipeline(df=frame, with_synthetic=with_synthetic, persist=False)
    summary = result["summary"]
    with_result = int(frame["pregnant"].notna().sum())
    summary["transfers_with_result"] = with_result
    summary["data_source"] = (
        f"{len(frame)} transfer records of your organization, read from the database; "
        f"{with_result} have a first pregnancy check result (Pregnant or Open)."
    )
    if with_synthetic:
        summary["data_source"] = "Synthetic self-test: injected anomalies were added to a copy of your records."
    return result
