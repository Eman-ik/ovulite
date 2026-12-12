"""The reports a role may produce, their filters and templates, and the anonymised research export (Phase 7d, DEC-141).

* SRS FR10.1 and BR10.1: a dataset per area (cases, transfer outcomes, inseminations, the laboratory, the embryo bank,
  predictions, grading, analytics), each produced only for the roles that may read that area: a veterinarian, who does
  no lab work, exports no OPU session, IVF batch, bank place or grading run (DEC-82, DEC-85).
* FR10.5 and BR10.5: a date range and the filters each dataset names (farm, client, donor, sire, status, result...),
  always inside the requester's organization, so a filter can only narrow what the requester may already see.
* FR10.8: predefined templates, a dataset with a period and filters, run like any export and named in the file.
* FR10.9: every export is kept in the audit trail with its dataset, format, filters, template and rows; `history()`
  lists them (the requester's own, or the organization's for an administrator).
* FR10.13: `research_rows()`: the transfers of clients who consented, with client, farm, staff and animal identifiers
  replaced by stable codes (an HMAC under the server's key: the same record has the same code in every export, and the
  code cannot be turned back into the name without the key).
"""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import ADMIN_ROLES, ANALYTICS_ROLES, LAB_READ_ROLES, RECORD_ROLES
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.opu_session import OPUSession
from app.models.user import User
from app.services.pregnancy_results import normalize_pregnancy_result

Filters = dict[str, object]


@dataclass(frozen=True)
class Dataset:
    key: str
    description: str
    roles: tuple
    date_field: str
    filters: tuple = ()
    build: Callable = field(default=None, compare=False)
    for_user: bool = False  # the rows depend on the reader's role


def _range(query, column, date_from, date_to):
    if date_from:
        query = query.filter(column >= date_from)
    if date_to:
        query = query.filter(column <= date_to)
    return query


def _farm(column, value):
    from sqlalchemy import func
    return func.lower(func.trim(func.coalesce(column, ""))) == str(value).strip().lower()


# ── The datasets ─────────────────────────────────────────────────────────────

def _transfers(db, org, date_from, date_to, f):
    q = (db.query(ETTransfer).options(joinedload(ETTransfer.recipient), joinedload(ETTransfer.protocol),
                                      joinedload(ETTransfer.technician),
                                      joinedload(ETTransfer.embryo).joinedload(Embryo.donor),
                                      joinedload(ETTransfer.embryo).joinedload(Embryo.sire))
         .filter(ETTransfer.organization_id == org))
    q = _range(q, ETTransfer.et_date, date_from, date_to)
    if f.get("farm"):
        q = q.filter(_farm(ETTransfer.farm_location, f["farm"]))
    if f.get("client_id"):
        q = q.filter(ETTransfer.client_id == f["client_id"])
    if f.get("technician_id"):
        q = q.filter(ETTransfer.technician_id == f["technician_id"])
    if f.get("donor_id") or f.get("sire_id"):
        q = q.join(Embryo, Embryo.embryo_id == ETTransfer.embryo_id)
        if f.get("donor_id"):
            q = q.filter(Embryo.donor_id == f["donor_id"])
        if f.get("sire_id"):
            q = q.filter(Embryo.sire_id == f["sire_id"])
    rows = []
    from app.schemas.et_transfer import decimal_text
    for t in q.order_by(ETTransfer.et_date.desc()).all():
        result = normalize_pregnancy_result(t.pc1_result)
        if f.get("result") and (result or "No result yet") != f["result"]:
            continue
        rows.append({
            "transfer_id": t.transfer_id, "et_number": t.et_number, "et_date": t.et_date,
            "farm_location": t.farm_location, "recipient_tag": t.recipient.tag_id if t.recipient else None,
            "donor_tag": t.embryo.donor.tag_id if t.embryo and t.embryo.donor else None,
            "sire_name": t.embryo.sire.name if t.embryo and t.embryo.sire else None,
            "embryo_stage": t.embryo.stage if t.embryo else None, "embryo_grade": t.embryo.grade if t.embryo else None,
            "fresh_or_frozen": t.embryo.fresh_or_frozen if t.embryo else None,
            "protocol": t.protocol.name if t.protocol else None,
            "technician": t.technician.name if t.technician else None, "bc_score": t.bc_score, "cl_side": t.cl_side,
            "cl_measure_mm": None if t.cl_measure_mm is None else decimal_text(t.cl_measure_mm),
            "pc1_result": result, "pc1_date": t.pc1_date,
        })
    return rows, ["Pregnancy results as the app shows them: Pregnant or Open (not pregnant); blank is no result yet",
                  "Sorted by transfer date, newest first"]


def _checks(db, org, date_from, date_to, f):
    from app.models.pregnancy_check import PregnancyCheck
    q = (db.query(PregnancyCheck, ETTransfer).join(ETTransfer, ETTransfer.transfer_id == PregnancyCheck.transfer_id)
         .filter(PregnancyCheck.organization_id == org, ETTransfer.organization_id == org))
    q = _range(q, PregnancyCheck.check_date, date_from, date_to)
    if f.get("farm"):
        q = q.filter(_farm(ETTransfer.farm_location, f["farm"]))
    if f.get("client_id"):
        q = q.filter(ETTransfer.client_id == f["client_id"])
    if f.get("result"):
        q = q.filter(PregnancyCheck.result == f["result"])
    rows = [{"check_id": c.check_id, "et_number": t.et_number, "et_date": t.et_date, "check_date": c.check_date,
             "days_after_transfer": c.days_post_transfer, "result": c.result, "method": c.method,
             "farm_location": t.farm_location}
            for c, t in q.order_by(PregnancyCheck.check_date.desc()).all()]
    return rows, ["One row per pregnancy check recorded; a transfer with several checks has several rows",
                  "Sorted by check date, newest first"]


def _inseminations(db, org, date_from, date_to, f):
    from app.models.insemination import InseminationCycle
    q = db.query(InseminationCycle).filter(InseminationCycle.organization_id == org)
    q = _range(q, InseminationCycle.insemination_date, date_from, date_to)
    if f.get("farm"):
        q = q.filter(_farm(InseminationCycle.farm, f["farm"]))
    if f.get("client_id"):
        q = q.filter(InseminationCycle.client_id == f["client_id"])
    if f.get("status"):
        q = q.filter(InseminationCycle.decision == f["status"])
    rows = []
    for c in q.order_by(InseminationCycle.cycle_id.desc()).all():
        checks = sorted(c.checks, key=lambda k: (k.check_date is None, k.check_date or date.min))
        rows.append({"cycle_id": c.cycle_id, "code": c.code, "animal_tag": c.animal_tag, "farm": c.farm,
                     "protocol_start_date": c.protocol_start_date, "decision": c.decision,
                     "insemination_date": c.insemination_date, "semen_type": c.semen_type, "sorted_sex": c.sorted_sex,
                     "straw_batch": c.straw_batch,
                     "last_check_result": checks[-1].result if checks else None,
                     "last_check_date": checks[-1].check_date if checks else None})
    return rows, ["Never counted in transfer rates (DEC-96); the date range applies to the insemination date"]


def _embryos(db, org, date_from, date_to, f):
    q = db.query(Embryo).options(joinedload(Embryo.donor), joinedload(Embryo.sire)).filter(Embryo.organization_id == org)
    q = _range(q, Embryo.opu_date, date_from, date_to)
    for key, column in (("donor_id", Embryo.donor_id), ("sire_id", Embryo.sire_id), ("status", Embryo.status),
                        ("client_id", Embryo.owner_client_id)):
        if f.get(key):
            q = q.filter(column == f[key])
    rows = [{"embryo_id": e.embryo_id, "donor_tag": e.donor.tag_id if e.donor else None,
             "sire_name": e.sire.name if e.sire else None, "opu_date": e.opu_date, "stage": e.stage, "grade": e.grade,
             "fresh_or_frozen": e.fresh_or_frozen, "cane_number": e.cane_number, "freezing_date": e.freezing_date,
             "status": e.status, "released_to": e.released_to, "released_on": e.released_on}
            for e in q.order_by(Embryo.embryo_id.desc()).all()]
    return rows, ["The date range applies to the OPU date; an embryo without one is left out of a dated export",
                  "Sorted by embryo id, newest first"]


def _bank(db, org, date_from, date_to, f):
    from app.models.client import Client
    from app.models.embryo_bank import StorageLocation
    q = (db.query(Embryo, StorageLocation).outerjoin(StorageLocation,
                                                     StorageLocation.location_id == Embryo.storage_location_id)
         .options(joinedload(Embryo.donor), joinedload(Embryo.sire))
         .filter(Embryo.organization_id == org, Embryo.status == "Frozen"))
    q = _range(q, Embryo.freezing_date, date_from, date_to)
    for key, column in (("donor_id", Embryo.donor_id), ("sire_id", Embryo.sire_id),
                        ("client_id", Embryo.owner_client_id)):
        if f.get(key):
            q = q.filter(column == f[key])
    owners = dict(db.query(Client.client_id, Client.name).filter(Client.organization_id == org))
    rows = [{"embryo_id": e.embryo_id, "tank": p.tank if p else None, "canister": p.canister if p else None,
             "cane": p.cane if p else None, "position": p.position if p else None,
             "owner": owners.get(e.owner_client_id) if e.owner_client_id else None,
             "donor_tag": e.donor.tag_id if e.donor else None, "sire_name": e.sire.name if e.sire else None,
             "stage": e.stage, "grade": e.grade, "freezing_date": e.freezing_date,
             "storage_end_date": e.storage_end_date}
            for e, p in q.order_by(Embryo.embryo_id).all()]
    return rows, ["In the bank: embryos recorded Frozen; a blank place is a place not recorded, never guessed",
                  "The date range applies to the freezing date"]


def _opu(db, org, date_from, date_to, f):
    from app.models.opu_session_donor import OPUSessionDonor
    q = db.query(OPUSession).filter(OPUSession.organization_id == org)
    q = _range(q, OPUSession.opu_date, date_from, date_to)
    if f.get("donor_id"):
        q = q.filter(OPUSession.donor_links.any(OPUSessionDonor.donor_id == f["donor_id"]))
    if f.get("farm"):
        q = q.filter(_farm(OPUSession.farm_location, f["farm"]))
    rows = [{"opu_id": s.opu_id, "opu_date": s.opu_date, "donor_tag": s.donor_label,
             "pooled": "yes" if s.pooled else "no", "farm_location": s.farm_location,
             "total_follicles": s.total_follicles, "oocytes_recovered": s.oocytes_recovered,
             "viable_oocytes": s.viable_oocytes, "grade_a_oocytes": s.grade_a_oocytes,
             "grade_b_oocytes": s.grade_b_oocytes, "grade_c_oocytes": s.grade_c_oocytes,
             "degenerated_oocytes": s.degenerated_oocytes}
            for s in q.order_by(OPUSession.opu_date.desc()).all()]
    return rows, ["A pooled session counts whole for each of its donors, never split", "Sorted by OPU date, newest first"]


def _ivf(db, org, date_from, date_to, f):
    from app.models.ivf_batch import IVFBatch
    q = db.query(IVFBatch).filter(IVFBatch.organization_id == org)
    q = _range(q, IVFBatch.ivf_date, date_from, date_to)
    if f.get("sire_id"):
        q = q.filter(IVFBatch.sire_id == f["sire_id"])
    rows = [{"ivf_batch_id": b.ivf_batch_id, "ivf_date": b.ivf_date, "opu_id": b.opu_id,
             "donor_tag": b.opu_session.donor_label if b.opu_session else None,
             "sire_name": b.sire.name if b.sire else None, "oocytes_used": b.oocytes_used,
             "mature_oocytes": b.mature_oocytes, "cleaved_embryos": b.cleaved_embryos, "blastocysts": b.blastocysts,
             "culture_media": b.culture_media, "semen_type": b.semen_type, "sorted_sex": b.sorted_sex,
             "embryologist": b.embryologist.name if b.embryologist else None}
            for b in q.order_by(IVFBatch.ivf_date.desc()).all()]
    return rows, ["A count not recorded is blank, never 0", "Sorted by IVF date, newest first"]


def _predictions(db, org, date_from, date_to, f):
    from sqlalchemy import cast, Date
    from app.models.prediction import Prediction
    q = (db.query(Prediction, ETTransfer.et_number).outerjoin(ETTransfer, ETTransfer.transfer_id == Prediction.transfer_id)
         .filter(Prediction.organization_id == org))
    q = _range(q, cast(Prediction.predicted_at, Date), date_from, date_to)
    rows = [{"prediction_id": p.prediction_id, "predicted_at": p.predicted_at, "et_number": et,
             "probability": p.probability, "risk_band": p.risk_band, "model_name": p.model_name,
             "model_version": p.model_version, "model_sha256": p.model_sha256,
             "used_for_the_case": "yes" if p.selected_for_case else "no",
             "retrospective": "yes" if p.is_retrospective else "no", "actual_outcome": p.actual_outcome}
            for p, et in q.order_by(Prediction.predicted_at.desc()).all()]
    return rows, ["Decision support only: the model's own verdict is in /predict/performance; no interval is quantified",
                  "Sorted by the time of the estimate, newest first"]


def _grading(db, org, date_from, date_to, f):
    from sqlalchemy import cast, Date
    from app.models.embryo_ai_assessment import EmbryoAIAssessment
    q = db.query(EmbryoAIAssessment).filter(EmbryoAIAssessment.organization_id == org)
    q = _range(q, cast(EmbryoAIAssessment.assessed_at, Date), date_from, date_to)
    rows = [{"assessment_id": a.assessment_id, "assessed_at": a.assessed_at, "embryo_id": a.embryo_id,
             "answer": a.answer, "confidence": a.confidence, "model_name": a.model_name,
             "model_version": a.model_version, "image_sha256": a.image_sha256}
            for a in q.order_by(EmbryoAIAssessment.assessed_at.desc()).all()]
    return rows, ["The grader's answer is kept apart from the recorded grade, never in it (DEC-112)"]


def _analytics(db, org, date_from, date_to, f):
    from collections import defaultdict
    from app.services import outcome_counts
    from app.services.lab_qc import _wilson
    q = db.query(ETTransfer).filter(ETTransfer.organization_id == org, ETTransfer.et_date.isnot(None))
    if f.get("farm"):
        q = q.filter(_farm(ETTransfer.farm_location, f["farm"]))
    q = _range(q, ETTransfer.et_date, date_from, date_to)
    months: dict = defaultdict(list)
    for t in q.all():
        months[t.et_date.strftime("%Y-%m")].append(t)
    rows = []
    for month in sorted(months):
        # SRS FR7.24: the same counts as the dashboard, the analytics and the public page (outcome_counts).
        counts = outcome_counts.first_check(months[month])
        n, with_result, pregnant = counts["transfers"], counts["with_result"], counts["pregnant"]
        low, high = _wilson(pregnant, with_result) if with_result else (None, None)
        rows.append({"month": month, "transfers": n, "with_a_result": with_result, "recheck": counts["recheck"],
                     "awaiting": counts["awaiting"], "lost_to_follow_up": counts["lost_to_follow_up"],
                     "failed_transfer": counts["failed_transfer"],  # DEC-186: embryo not deposited
                     "pregnant": pregnant,
                     "first_check_rate_pct": round(pregnant / with_result * 100, 1) if with_result else None,
                     "ci95_low_pct": None if low is None else round(low * 100, 1),
                     "ci95_high_pct": None if high is None else round(high * 100, 1)})
    return rows, ["First-check pregnancy rate by month of transfer: pregnant over transfers with a result (Pregnant or "
                  "Open); a transfer awaiting its check, to be checked again or lost to follow-up is left out of the "
                  "rate, never counted as not pregnant",
                  "95% Wilson interval; a month with few results has a wide interval and proves little"]


def _qc_audit(db, org, date_from, date_to, f, user):
    """SRS FR8.12 (Phase 7f): quality control's findings with the run that raised each, its state, who acted and how it was
    resolved; the settings and the runs in the opening lines. Alerts about operators as the reader may see them (FR7.27)."""
    from app.services import qc_alerts
    from app.services.qc_data import run_organization_qc

    result = run_organization_qc(db, org)
    summary = result["summary"]
    alerts = qc_alerts.with_states(db, org, [qc_alerts.normalize(a) for a in result["alerts"]])
    rows = []
    for a in qc_alerts.visible(alerts, user):
        month = a.get("period") or ""
        if (date_from and month < date_from.strftime("%Y-%m")) or (date_to and month > date_to.strftime("%Y-%m")):
            continue
        if f.get("status") and a["status"] != f["status"]:
            continue
        rows.append({
            "state": a["status"], "severity": a["severity"], "subject": a.get("entity") or a["entity_id"],
            "measure": a.get("metric_label") or a["metric"], "month": month, "continues_to": a.get("continues_to"),
            "value": a.get("metric_value"), "expected_low": a.get("expected_low"),
            "expected_high": a.get("expected_high"), "cases": a.get("cases"), "methods": ", ".join(a.get("methods") or []),
            "still_detected": a.get("still_detected"), "run": a.get("run_key"), "first_raised_by_run": a.get("first_run_key"),
            "first_raised_at": a.get("first_raised_at"), "acknowledged_by": a.get("acknowledged_by"),
            "acknowledged_at": a.get("acknowledged_at"), "assigned_to": a.get("assigned_to"),
            "note": a.get("acknowledgement_note"), "resolved_by": a.get("resolved_by"), "resolved_at": a.get("resolved_at"),
            "resolution": a.get("resolution"), "cautions": " ".join(a.get("cautions") or []),
        })
    runs = qc_alerts.runs(db, user, 10)
    few = result["too_few_cases"]
    notes = [
        f"Run {summary['run_key']}: {summary['observations']} operator months; {summary['observations_required']} "
        "are needed" + (f". STOPPED: {summary['reason']}" if summary["status"] == "stopped" else ""),
        f"Baseline: {summary['baseline']}. Known seasons: {summary['seasons']}",
        "Severity: critical when at least 2 of the 3 methods agree; warning when one signals. No finding says why",
        f"Left out with fewer than {few['minimum']} cases: {len(few['technician_months'])} operators' months; "
        f"{len(few['laboratory_operator_months'])} laboratory operators' months; {len(few['media_months'])} media months",
        "Runs kept: " + ("; ".join(f"{r['run_key']} on {r['run_at']:%Y-%m-%d %H:%M} by {r['run_by']} ({r['status']}; "
                                   f"{r['alerts']} alerts)" for r in runs) or "none"),
        "Settings: " + "; ".join(f"{k} = {v}" for k, v in summary["settings"].items()),
    ]
    if not qc_alerts.sees_operators(user):
        notes.append("Alerts about operators are for administrators and are not in this file (SRS FR7.27)")
    return rows, notes


# ── FR10.13: the anonymised research export ──────────────────────────────────

CODE_PREFIX = {"client": "CL", "farm": "FA", "staff": "ST", "recipient": "RE", "donor": "DO", "sire": "SI",
               "transfer": "TR"}


def code(kind: str, value) -> Optional[str]:
    """A stable code for a name or record: the same input gives the same code in every export; without the server's
    key it cannot be traced back."""
    if value is None or str(value).strip() == "":
        return None
    from app.auth.security import SECRET_KEY
    digest = hmac.new(SECRET_KEY.encode("utf-8"), f"research:{kind}:{str(value).strip().lower()}".encode("utf-8"),
                      hashlib.sha256).hexdigest()
    return f"{CODE_PREFIX[kind]}-{digest[:10]}"


def _coded_row(t) -> dict:
    """One transfer with codes instead of names (FR10.13, DEC-146)."""
    from app.schemas.et_transfer import decimal_text
    e = t.embryo
    return {
        "transfer_code": code("transfer", t.transfer_id), "et_date": t.et_date,
        "client_code": code("client", t.client_id), "farm_code": code("farm", t.farm_location),
        "recipient_code": code("recipient", t.recipient_id), "recipient_breed": t.recipient.breed if t.recipient else None,
        "donor_code": code("donor", e.donor_id) if e else None, "sire_code": code("sire", e.sire_id) if e else None,
        "technician_code": code("staff", t.technician.name if t.technician else None),
        "embryo_stage": e.stage if e else None, "embryo_grade": e.grade if e else None,
        "fresh_or_frozen": e.fresh_or_frozen if e else None, "protocol": t.protocol.name if t.protocol else None,
        "bc_score": t.bc_score, "cl_measure_mm": None if t.cl_measure_mm is None else decimal_text(t.cl_measure_mm),
        "cl_side": t.cl_side, "heat_day": t.heat_day,
        "pc1_result": normalize_pregnancy_result(t.pc1_result),
        "pc2_result": normalize_pregnancy_result(t.pc2_result),
    }


CODE_NOTE = ("Client, farm, staff, recipient, donor, sire and transfer identifiers are stable codes (HMAC under the "
             "server's key): the same record has the same code in every export and cannot be traced back without the key")


def _with_parts(db, org):
    return (db.query(ETTransfer).options(joinedload(ETTransfer.recipient), joinedload(ETTransfer.protocol),
                                         joinedload(ETTransfer.technician),
                                         joinedload(ETTransfer.embryo).joinedload(Embryo.donor),
                                         joinedload(ETTransfer.embryo).joinedload(Embryo.sire))
            .filter(ETTransfer.organization_id == org))


def _coded_transfers(db, org, date_from, date_to, f):
    """Inside the programme, for its own researcher: no client's consent is needed, and no name is in the file. A file for
    an outside partner is research_rows(), consenting clients only."""
    rows = []
    for t in _range(_with_parts(db, org), ETTransfer.et_date, date_from, date_to).order_by(ETTransfer.et_date).all():
        row = _coded_row(t)
        if f.get("result") and (row["pc1_result"] or "No result yet") != f["result"]:
            continue
        rows.append(row)
    return rows, [CODE_NOTE, "For use inside the programme: an outside partner gets the research export, which holds consenting clients only",
                  "Pregnancy results as the app shows them: Pregnant or Open (not pregnant); blank is no result yet"]


DATASETS: dict[str, Dataset] = {d.key: d for d in (
    Dataset("transfers", "Embryo transfers (cases) with recipient, donor, sire and outcome", RECORD_ROLES,
            "transfer date", ("farm", "client_id", "donor_id", "sire_id", "technician_id", "result"), _transfers),
    Dataset("pregnancy-checks", "Transfer outcomes: every pregnancy check with its day and result", RECORD_ROLES,
            "check date", ("farm", "client_id", "result"), _checks),
    Dataset("inseminations", "Insemination cycles with their decision and latest check", RECORD_ROLES,
            "insemination date", ("farm", "client_id", "status"), _inseminations),
    Dataset("embryos", "Embryos with donor, sire, grade and status", RECORD_ROLES, "OPU date",
            ("donor_id", "sire_id", "status", "client_id"), _embryos),
    Dataset("bank", "The embryo bank: frozen embryos by place, owner, donor and sire", LAB_READ_ROLES,
            "freezing date", ("donor_id", "sire_id", "client_id"), _bank),
    Dataset("opu-sessions", "Ovum pick-up sessions with recovery and oocyte grading", LAB_READ_ROLES, "OPU date",
            ("donor_id", "farm"), _opu),
    Dataset("ivf-batches", "IVF batches with oocytes, cleavage, blastocysts and medium", LAB_READ_ROLES, "IVF date",
            ("sire_id",), _ivf),
    Dataset("predictions", "Pregnancy estimates with the model that made them", RECORD_ROLES, "estimate date", (),
            _predictions),
    Dataset("grading", "Embryo grading runs with the grader's answer and model", LAB_READ_ROLES, "grading date", (),
            _grading),
    Dataset("analytics", "First-check pregnancy rate by month, with its 95% interval", ANALYTICS_ROLES,
            "transfer date", ("farm",), _analytics),
    Dataset("qc-audit", "Quality control audit: every alert with its run, state and resolution", LAB_READ_ROLES,
            "alert month", ("status",), _qc_audit, for_user=True),
    # The researcher's file (DEC-146): every transfer, with codes where a client, a farm, a person or an animal is named.
    Dataset("coded-transfers", "Transfers for analysis, with codes instead of client, farm, staff and animal names",
            ANALYTICS_ROLES, "transfer date", ("result",), _coded_transfers),
)}
FILTER_TYPES = {"farm": str, "client_id": int, "donor_id": int, "sire_id": int, "technician_id": int, "status": str,
                "result": str}


def may_read(user: User, key: str) -> bool:
    """BR10.1: the dataset is one the requester's role may read."""
    dataset = DATASETS.get(key)
    return dataset is not None and user.role in dataset.roles  # as require_role() decides


def available(user: User) -> list[Dataset]:
    return [d for d in DATASETS.values() if may_read(user, d.key)]


def check_filters(dataset: Dataset, filters: Filters) -> Filters:
    """FR10.5: only the filters this dataset names; values as their type."""
    unknown = set(filters) - set(dataset.filters)
    if unknown:
        raise HTTPException(422, f"The {dataset.key} report does not filter by {', '.join(sorted(unknown))}; it filters "
                                 f"by {', '.join(dataset.filters) or 'date only'}")
    out = {}
    for key, value in filters.items():
        try:
            out[key] = FILTER_TYPES[key](value)
        except (TypeError, ValueError):
            raise HTTPException(422, f"Filter {key} must be a {FILTER_TYPES[key].__name__}")
    return out


def filters_text(dataset: Dataset, date_from, date_to, filters: Filters) -> str:
    parts = []
    if date_from or date_to:
        parts.append(f"{dataset.date_field} from {date_from or 'the first record'} to {date_to or 'the last record'}")
    parts += [f"{key} = {value}" for key, value in sorted(filters.items())]
    return "; ".join(parts) or "none: every record"


# ── FR10.8: templates ────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Template:
    key: str
    title: str
    dataset: str
    period_days: Optional[int] = None
    this_year: bool = False
    filters: tuple = ()


TEMPLATES = {t.key: t for t in (
    Template("outcomes-last-90-days", "Transfer outcomes, the last 90 days", "transfers", period_days=90),
    Template("checks-this-year", "Pregnancy checks this year", "pregnancy-checks", this_year=True),
    Template("inseminations-this-year", "Inseminations this year", "inseminations", this_year=True),
    Template("frozen-stock", "Frozen embryo stock by place and owner", "bank"),
    Template("opu-last-year", "OPU sessions, the last 365 days", "opu-sessions", period_days=365),
    Template("monthly-rates", "First-check pregnancy rate by month", "analytics"),
    Template("estimates-last-90-days", "Pregnancy estimates, the last 90 days", "predictions", period_days=90),
)}


def template_range(t: Template, today: Optional[date] = None) -> tuple[Optional[date], Optional[date]]:
    today = today or date.today()
    if t.period_days:
        return today - timedelta(days=t.period_days - 1), today
    if t.this_year:
        return date(today.year, 1, 1), today
    return None, None


def templates_for(user: User) -> list[dict]:
    out = []
    for t in TEMPLATES.values():
        if may_read(user, t.dataset):
            start, end = template_range(t)
            out.append({"key": t.key, "title": t.title, "dataset": t.dataset,
                        "date_from": start, "date_to": end, "filters": dict(t.filters)})
    return out


# ── FR10.9: the reports produced ─────────────────────────────────────────────

def history(db: Session, user: User, limit: int = 200) -> list[dict]:
    """Every export (and client report) produced, newest first: the requester's own, or the organization's for an
    administrator. Kept in the audit trail, so nothing here can be edited."""
    from app.models.audit_event import EXPORT_PRODUCED, AuditEvent
    q = db.query(AuditEvent).filter(AuditEvent.organization_id == user.organization_id,
                                    AuditEvent.event_type == EXPORT_PRODUCED)
    if user.role not in ADMIN_ROLES:
        q = q.filter(AuditEvent.actor_user_id == user.user_id)
    rows = q.order_by(AuditEvent.audit_id.desc()).limit(limit).all()
    return [{"audit_id": e.audit_id, "produced_at": e.occurred_at, "by": e.actor_label, "role": e.actor_role,
             "report": (e.detail or {}).get("dataset") or e.target_id, "format": (e.detail or {}).get("format"),
             "filters": (e.detail or {}).get("filters"), "template": (e.detail or {}).get("template"),
             "rows": (e.detail or {}).get("rows"), "made_on": (e.detail or {}).get("made_on", "server")}
            for e in rows]


def research_rows(db: Session, user: User) -> tuple[list[dict], list[str]]:
    from app.models.client import Client
    org = user.organization_id
    consenting = {c.client_id for c in db.query(Client).filter(Client.organization_id == org,
                                                                Client.research_consent.is_(True),
                                                                Client.research_consent_on <= date.today())}
    transfers = _with_parts(db, org).order_by(ETTransfer.et_date).all()
    rows, left_out = [], 0
    for t in transfers:
        if t.client_id not in consenting:
            left_out += 1
            continue
        rows.append(_coded_row(t))
    notes = [f"Clients with research consent recorded: {len(consenting)}; their transfers: {len(rows)}",
             f"Left out: {left_out} transfers whose client gave no consent or is not recorded",
             CODE_NOTE,
             "Pregnancy results as the app shows them: Pregnant or Open (not pregnant); blank is no result yet"]
    return rows, notes
