"""One embryo, described from its own records and the installed models' kept results (SRS FR6.20, DEC-77; Phase 7g).

Looked up by its ID, never by a question; nothing is generated: every sentence states a saved value or that it is not
recorded. Any AI part is labelled decision support and carries its model's own limits. An embryo with no graded image is
described as having no AI grade; no value is invented. Laboratory steps are for the roles that read the laboratory.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.auth.dependencies import LAB_READ_ROLES
from app.models.donor import Donor
from app.models.embryo import Embryo
from app.models.embryo_ai_assessment import EmbryoAIAssessment
from app.models.embryo_bank import EmbryoThaw
from app.models.embryo_observation import ObservationStageLabel
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.prediction import Prediction
from app.models.sire import Sire
from app.models.user import User
from app.services.pregnancy_results import normalize_pregnancy_result
from app.services import embryo_codes

ANSWER = {"usable": "usable (grade 1 or 2)", "poor": "poor (grade 3)"}
ORIGIN = {"IVF": "made here by IVF", "MOET": "flushed (MOET)", "Brought in": "brought in from elsewhere"}


def _day(value) -> str:
    if isinstance(value, datetime):
        value = value.date()
    return f"{value.day} {value:%B %Y}" if isinstance(value, date) else str(value)


def _stage(code: Optional[int]) -> str:
    return f"IETS stage {code} ({ObservationStageLabel.LABELS.get(code, 'unknown')})"


def describe(db: Session, user: User, embryo: Embryo) -> dict:
    org, lab = user.organization_id, user.role in LAB_READ_ROLES
    missing: list[str] = []

    def known(value, text: str, name: str) -> Optional[str]:
        if value is None or value == "":
            missing.append(name)
            return None
        return text

    def join(*sentences) -> str:
        return " ".join(s for s in sentences if s)

    donor = db.query(Donor).filter(Donor.donor_id == embryo.donor_id, Donor.organization_id == org).first()
    sire = db.query(Sire).filter(Sire.sire_id == embryo.sire_id, Sire.organization_id == org).first()
    session = db.query(OPUSession).filter(OPUSession.opu_id == embryo.opu_id, OPUSession.organization_id == org).first() \
        if embryo.opu_id else None
    pooled = bool(session is not None and session.pooled)
    parts = []

    origin = join(
        known(embryo.origin, f"Embryo {embryo_codes.label(embryo)} was {ORIGIN.get(embryo.origin, embryo.origin)}.", "origin"),
        f"Its eggs came from a pooled session, so it has no single donor ({session.donor_label})." if pooled else
        known(donor, f"Donor {donor.tag_id}{f' ({donor.breed})' if donor and donor.breed else ''}." if donor else "", "donor"),
        known(sire, f"Sire {sire.name}{f' ({sire.breed})' if sire and sire.breed else ''}." if sire else "", "sire"),
        known(embryo.opu_date, f"Eggs collected on {_day(embryo.opu_date)}." if embryo.opu_date else "", "OPU date"))
    if lab and embryo.ivf_batch_id:
        batch = db.query(IVFBatch).filter(IVFBatch.ivf_batch_id == embryo.ivf_batch_id, IVFBatch.organization_id == org).first()
        if batch is not None:
            origin = join(origin, f"IVF batch {batch.ivf_batch_id}" + (f" on {_day(batch.ivf_date)}" if batch.ivf_date else "")
                          + (f", sorted semen ({batch.sorted_sex})" if getattr(batch, "sorted_sex", None) else "") + ".")
    parts.append({"title": "Origin", "text": origin or "Nothing about its origin is recorded.", "ai": False})

    seen = join(
        known(embryo.stage, f"Recorded at {_stage(embryo.stage)}." if embryo.stage is not None else "", "stage"),
        known(embryo.grade, f"The embryologist's grade is {embryo.grade}." if embryo.grade is not None else "", "embryologist's grade"))
    if lab:
        looks = sorted(embryo.observations, key=lambda o: (o.day_number is None, o.day_number or 0))
        seen = join(seen, "Laboratory looks: " + "; ".join(
            f"day {o.day_number}" + (f", {_stage(o.stage)}" if o.stage is not None else "")
            + (f", grade {o.grade}" if o.grade is not None else "") + (", arrested" if o.is_arrested else "") for o in looks)
            + "." if looks else "No laboratory look is recorded.")
    parts.append({"title": "What the embryologist recorded", "text": seen or "Neither a stage nor a grade is recorded.", "ai": False})

    store = []
    if embryo.fresh_or_frozen == "Frozen":
        store.append("It is frozen" + (f", on {_day(embryo.freezing_date)}" if embryo.freezing_date else ", the date not recorded") + ".")
        if embryo.storage_location_label:
            store.append(f"It is in the bank at {embryo.storage_location_label}.")
        thaw = db.query(EmbryoThaw).filter(EmbryoThaw.embryo_id == embryo.embryo_id, EmbryoThaw.organization_id == org).first()
        store.append(f"Thawed on {_day(thaw.thawed_at)}; it {'survived' if thaw.survived else 'did not survive'}." if thaw
                     else "No thaw is recorded.")
    elif embryo.fresh_or_frozen:
        store.append(f"It is {embryo.fresh_or_frozen.lower()}.")
    else:
        missing.append("fresh or frozen")
    store.append(f"Its status is {embryo.status}." if embryo.status else "")
    if not embryo.status:
        missing.append("status")
    if embryo.status == "Discarded" and embryo.discarded_reason:
        store.append(f"Discarded: {embryo.discarded_reason}.")
    if embryo.released_on:
        store.append(f"Released on {_day(embryo.released_on)} to {embryo.released_to}.")
    parts.append({"title": "Storage and status", "text": join(*store) or "Nothing about its storage or status is recorded.", "ai": False})

    transfer = (db.query(ETTransfer).filter(ETTransfer.embryo_id == embryo.embryo_id, ETTransfer.organization_id == org)
                .order_by(ETTransfer.et_date.desc()).first())
    if transfer is None:
        parts.append({"title": "Transfer", "text": "No transfer of this embryo is recorded.", "ai": False})
    else:
        from app.services.transfer_labels import FAILED_TEXT, et_label, failed

        result = normalize_pregnancy_result(transfer.pc1_result)
        outcome = ((f"{FAILED_TEXT}." if failed(transfer) else "She was lost to follow-up.") if transfer.follow_up_lost_on else
                   f"The first check says {result}{' (not pregnant)' if result == 'Open' else ''}"
                   + (f", on {_day(transfer.pc1_date)}" if transfer.pc1_date else "") + "." if result else "No first-check result is recorded.")
        parts.append({"title": "Transfer", "ai": False, "text": join(
            f"Transferred as {et_label(transfer)} on {_day(transfer.et_date)}"
            + (f" to recipient {transfer.recipient.tag_id}" if transfer.recipient else "") + ".", outcome)})

    parts.append(_grader_part(db, org, embryo))
    parts.append(_estimate_part(db, org, transfer))
    if missing:
        parts.append({"title": "Not recorded", "text": "Not recorded for this embryo: " + ", ".join(missing) + ".", "ai": False})
    return {"embryo_id": embryo.embryo_id, "described_at": datetime.now().isoformat(timespec="seconds"), "parts": parts,
            "note": "Written from this embryo's saved records and the installed models' kept results only. It answers no "
                    "question; open the records for more."}


def _grader_part(db: Session, org: int, embryo: Embryo) -> dict:
    title = "AI grade (decision support)"
    rows = (db.query(EmbryoAIAssessment).filter(EmbryoAIAssessment.embryo_id == embryo.embryo_id,
                                                EmbryoAIAssessment.organization_id == org)
            .order_by(EmbryoAIAssessment.assessed_at.desc()).all())
    if not rows:
        return {"title": title, "ai": True, "text": "No AI grade: no image of this embryo has been graded."}
    last = rows[0]
    said = ANSWER.get(last.answer, None) or f"grade {last.predicted_grade}"
    text = (f"The grader answered {said}, with its own probability {float(last.confidence):.0%}, on {_day(last.assessed_at)} "
            f"(model {last.model_version}).")
    manual = {1: "usable", 2: "usable", 3: "poor"}.get(embryo.grade)
    if last.answer and manual:
        text += (" That agrees with the embryologist's grade." if manual == last.answer else
                 " That differs from the embryologist's grade; both are kept, and the embryologist's stands.")
    elif last.answer:
        text += " The embryologist's grade is not one it can be compared with."
    if len(rows) > 1:
        text += f" {len(rows)} answers are kept in all."
    return {"title": title, "ai": True, "text": text + " Decision support, not a diagnosis: the grader was tested on "
            "published images, not on this programme's embryos."}


def _estimate_part(db: Session, org: int, transfer: Optional[ETTransfer]) -> dict:
    from app.services.model_verdict import for_version

    title = "Pregnancy estimate (decision support)"
    row = None
    if transfer is not None:
        row = (db.query(Prediction).filter(Prediction.organization_id == org, Prediction.transfer_id == transfer.transfer_id)
               .order_by(Prediction.selected_for_case.desc(), Prediction.predicted_at.desc()).first())
    if row is None:
        return {"title": title, "ai": True, "text": "No pregnancy estimate is kept for a transfer of this embryo."}
    used = " It is the estimate marked used for that transfer." if row.selected_for_case else \
        " It is not the estimate marked used for that transfer."
    if row.is_retrospective:
        used = " It was made after the outcome was recorded, so it counts for nothing."
    return {"title": title, "ai": True, "text": f"An estimate of {float(row.probability):.1%} was made on {_day(row.predicted_at)} "
            f"(model {row.model_version})." + used + " " + for_version(row.model_version)["statement"]}
