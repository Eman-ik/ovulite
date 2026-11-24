"""QC input from the organization's own records in PostgreSQL (SRS Module 8; Phase 7f, DEC-144).

QC used to read docs/dataset/ovulite_cleaned_et_data.csv: one 482-row export, shown alike to every organization.
It now reads the signed-in user's organization's transfers and laboratory records and runs the three methods over them
(ml/qc), in memory. A value that is not recorded stays missing, so an average with no data is null, never 0.

* The figures are the programme's own (FR7.24): a first check counts as Pregnant or Open through
  `normalize_pregnancy_result()`, and a transfer lost to follow-up has no result.
* An operator renamed, or recorded twice, has one history (FR8.16, `one_history`).
* Before any operator-level alert is raised, the association between the operators and the months they worked is
  measured (FR8.17).
* A fall in the prediction model's performance is one of the findings (FR8.11, `model_monitoring.drift`).
"""

import hashlib
import json
import threading
import time
from datetime import date

from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.models import ControlledListItem, Donor, Embryo, ETTransfer, IVFBatch, IVMBatch, OPUSession, Prediction, Protocol
from app.models import RecordCorrection, Technician
from app.services.pregnancy_results import normalize_pregnancy_result

# One run takes about a second, and the QC page asks several endpoints at once. Results are reused per organization until
# its records or the settings change (see _fingerprint), and at most for _CACHE_SECONDS.
_CACHE_SECONDS = 600
_cache: dict[int, tuple[tuple, float, dict]] = {}
_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


def _number(value):
    return float(value) if value is not None else None


def organization_qc_records(db: Session, organization_id: int) -> list[dict]:
    """One record per transfer of this organization, named as ml.qc.features.frame_from_records expects."""
    from app.services import one_history

    people = one_history.operators(db, organization_id)
    rows = (
        db.query(ETTransfer, Embryo, Donor, Protocol)
        .outerjoin(Embryo, and_(Embryo.embryo_id == ETTransfer.embryo_id, Embryo.organization_id == organization_id))
        .outerjoin(Donor, and_(Donor.donor_id == Embryo.donor_id, Donor.organization_id == organization_id))
        .outerjoin(Protocol, and_(Protocol.protocol_id == ETTransfer.protocol_id,
                                  Protocol.organization_id == organization_id))
        .filter(ETTransfer.organization_id == organization_id)
        .order_by(ETTransfer.transfer_id)
        .all()
    )
    records = []
    for t, embryo, donor, protocol in rows:
        person = people.get(t.technician_id)
        records.append({
            "et_number": t.et_number,
            "et_date": t.et_date,
            "technician_key": person.technician_id if person else None,
            "technician_name": person.name if person else None,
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
            "pc1_result": None if t.follow_up_lost_on is not None else normalize_pregnancy_result(t.pc1_result),
        })
    return records


def _settings_text() -> str:
    """Everything that decides what a run finds, as one text; an unreadable setting is part of it."""
    from ml.qc.config import SettingsError, load_settings

    try:
        return json.dumps(load_settings().as_dict(), sort_keys=True)
    except SettingsError as error:
        return str(error)


def _fingerprint(db: Session, organization_id: int) -> tuple:
    """Changes whenever a record QC reads is added, removed or edited, or a setting changes."""
    def stats(*columns, model):
        return tuple(db.query(*columns).filter(model.organization_id == organization_id).one())

    def rows(*columns, model):
        return tuple(sorted(map(tuple, db.query(*columns).filter(model.organization_id == organization_id))))

    return (
        stats(func.count(ETTransfer.transfer_id), func.max(ETTransfer.transfer_id), func.max(ETTransfer.updated_at),
              model=ETTransfer),
        stats(func.count(Embryo.embryo_id), func.max(Embryo.updated_at), model=Embryo),
        # A technician's or a medium's name and the record it is counted with (FR8.16).
        rows(Technician.technician_id, Technician.name, func.coalesce(Technician.same_person_as_id, 0), model=Technician),
        rows(ControlledListItem.item_id, ControlledListItem.name, func.coalesce(ControlledListItem.merged_into_id, 0),
             model=ControlledListItem),
        stats(func.count(Protocol.protocol_id), func.max(Protocol.protocol_id), model=Protocol),
        stats(func.count(OPUSession.opu_id), func.max(OPUSession.updated_at), model=OPUSession),
        stats(func.count(IVMBatch.ivm_batch_id), func.max(IVMBatch.updated_at), model=IVMBatch),
        stats(func.count(IVFBatch.ivf_batch_id), func.max(IVFBatch.updated_at), model=IVFBatch),
        stats(func.count(Prediction.prediction_id), func.count(Prediction.actual_outcome),
              func.max(Prediction.actual_outcome_recorded_at), model=Prediction),
        # Every correction (FR2.46, migration 027), whatever the clock's resolution (see analytics_data._fingerprint).
        stats(func.count(RecordCorrection.correction_id), func.max(RecordCorrection.correction_id),
              model=RecordCorrection),
        date.today().isoformat(),  # the monitoring windows move with the day (FR8.11)
        _settings_text(),
    )


def run_organization_qc(db: Session, organization_id: int, *, with_synthetic: bool = False,
                        fresh: bool = False) -> dict:
    """Quality control over this organization's records. Nothing is written to disk.

    The result is reused while the records are unchanged; fresh=True recomputes. with_synthetic runs the detector's
    self-test: synthetic months are added to a copy of the records to check that they are found. That result is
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
        result = _compute(db, organization_id, key=key)
        _cache[organization_id] = (key, time.monotonic(), result)
        return result


def run_key(organization_id: int, key: tuple) -> str:
    """The run's identity (FR8.7): the same records under the same settings have the same key."""
    return "QC-" + hashlib.sha256(repr((organization_id, key)).encode("utf-8")).hexdigest()[:10].upper()


def _confound(frame, laboratory: list) -> dict:
    """FR8.17: per group of operators, the association between the operator and the month worked (Cramér's V)."""
    from app.services.comparisons import STRONG_ASSOCIATION, cramers_v
    from ml.qc.detect import OPERATOR
    from ml.qc.features import NOT_RECORDED, TRANSFERS

    pairs = {}
    if len(frame):
        known = frame[(frame["technician_name"] != NOT_RECORDED) & frame["year_month"].notna()]
        pairs[TRANSFERS] = (list(known["technician_name"]), [str(m) for m in known["year_month"]])
    for group in {o.group for o in laboratory if o.entity_type == OPERATOR}:
        rows = [o for o in laboratory if o.group == group and o.entity_type == OPERATOR]
        pairs[group] = ([o.entity_id for o in rows for _ in range(o.cases)], [o.period for o in rows for _ in range(o.cases)])
    out = {}
    for group, (who, when) in pairs.items():
        v = cramers_v(who, when)
        if v is None:
            text = ("Whether operators worked in different months could not be measured (one operator or one month): the "
                    "difference may reflect timing or case mix rather than the operator.")
        elif v >= STRONG_ASSOCIATION:
            text = (f"Operators worked in different months (association {v:.2f}, 0 none to 1 complete): the difference may "
                    "reflect timing or case mix rather than the operator.")
        else:
            text = f"Operators worked in much the same months (association {v:.2f}, 0 none to 1 complete)."
        out[group] = {"v": v, "strong": v is None or v >= STRONG_ASSOCIATION, "text": text}
    return out


def _compute(db: Session, organization_id: int, *, with_synthetic: bool = False, key: tuple | None = None) -> dict:
    from app.services import lab_qc, model_monitoring
    from ml.qc.features import frame_from_records
    from ml.qc.run_pipeline import run_qc_pipeline

    frame = frame_from_records(organization_qc_records(db, organization_id))
    laboratory, too_few = lab_qc.observations(db, organization_id)
    confound = _confound(frame, laboratory)
    result = run_qc_pipeline(df=frame, with_synthetic=with_synthetic, persist=False, extra=laboratory, confound=confound)
    summary = result["summary"]
    result["too_few_cases"].update(too_few)
    with_result = int(frame["pregnant"].notna().sum())
    summary["transfers_with_result"] = with_result
    summary["confound"] = [{"group": g, **c} for g, c in sorted(confound.items())]
    summary["data_source"] = (
        f"{len(frame)} transfer records of your organization, read from the database; "
        f"{with_result} have a first pregnancy check result (Pregnant or Open)."
    )
    if with_synthetic:
        summary["data_source"] = "Synthetic self-test: injected anomalies were added to a copy of your records."
        return result
    # FR8.11: the model's own performance, when its outcomes allow it; a stopped run raises nothing.
    monitoring = model_monitoring.drift(db, organization_id)
    summary["model_drift"] = monitoring["note"]
    if summary["status"] != "stopped":
        result["alerts"] += monitoring["findings"]
        summary["total_alerts"] = len(result["alerts"])
    summary["run_key"] = run_key(organization_id, key if key is not None else _fingerprint(db, organization_id))
    for alert in result["alerts"]:
        alert["run_key"] = summary["run_key"]
    return result
