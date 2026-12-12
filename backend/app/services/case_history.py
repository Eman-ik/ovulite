"""A case's history as a timeline (SRS FR2.5, BR2.5; demo critical path step 5, DEC-107).

From the records themselves: OPU, IVM, IVF, freezing, each move in the frozen embryo bank and the thaw (migration
029), the transfer, every pregnancy check with its method and day (migration 033), lost to follow-up, and each
calving or loss. An event recorded without a date is kept, marked "date not recorded" by the screen and listed last,
never given a date (BR2.5, DR-31). Nothing is inferred: an unrecorded stage is left out. The case's review flags come
with their state (migration 032).
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

from app.models.calving_record import CalvingRecord
from app.models.embryo_bank import EmbryoMove, EmbryoThaw
from app.models.et_transfer import ETTransfer
from app.models.pregnancy_check import PregnancyCheck
from app.services import pregnancy_course
from app.models.review_flag import ReviewFlag
from app.schemas.et_transfer import decimal_text  # 18 mm, not the column's 18.00

RESULT_TONE = {"Pregnant": "positive", "Open": "negative", "Recheck": "pending", "Lost": "danger"}
RESULT_TEXT = {"Open": "Open (not pregnant)", "Lost": "Lost (a confirmed pregnancy no longer present)"}
CALVING_TEXT = {"Live Birth": ("Calving: live birth", "positive"), "Stillbirth": ("Calving: stillbirth", "danger"),
                "Abortion": ("Pregnancy lost (abortion)", "danger")}


def _event(kind: str, when: Optional[date], label: str, record_id, detail: Optional[str] = None,
           tone: str = "neutral") -> dict:
    return {"kind": kind, "date": when.isoformat() if when else None, "label": label, "detail": detail,
            "record_id": record_id, "tone": tone}


def events(db: Session, transfer: ETTransfer, org_id: int, metadata=None) -> list[dict]:
    out: list[dict] = []
    embryo = transfer.embryo if transfer.embryo and transfer.embryo.organization_id == org_id else None
    if embryo:
        opu = embryo.opu_session
        if opu and opu.organization_id == org_id:
            out.append(_event("opu", opu.opu_date, "Ovum pickup (OPU)", opu.opu_id,
                              f"Donor {opu.donor_label}" if opu.donor_label else None, "info"))
        elif embryo.opu_date:
            out.append(_event("opu", embryo.opu_date, "Ovum pickup (date recorded on the embryo)", embryo.embryo_id,
                              tone="info"))
        batch = embryo.ivf_batch
        if batch and batch.organization_id == org_id:
            ivm = batch.ivm_batch
            if ivm and ivm.organization_id == org_id:
                out.append(_event("ivm", ivm.ivm_date, "Oocyte maturation (IVM)", ivm.ivm_batch_id, tone="info"))
            sire = batch.sire.name if getattr(batch, "sire", None) else None
            out.append(_event("ivf", batch.ivf_date, "Fertilization (IVF)", batch.ivf_batch_id,
                              f"Sire {sire}" if sire else None, "info"))
        grade = " · ".join(p for p in (f"stage {embryo.stage}" if embryo.stage else None,
                                       f"grade {embryo.grade}" if embryo.grade else None) if p)
        if embryo.freezing_date:
            out.append(_event("freezing", embryo.freezing_date, "Embryo frozen", embryo.embryo_id, grade or None, "info"))
        for move in (db.query(EmbryoMove).filter(EmbryoMove.embryo_id == embryo.embryo_id,
                                                 EmbryoMove.organization_id == org_id)
                     .order_by(EmbryoMove.moved_on, EmbryoMove.move_id)):
            where = move.to_location.label if move.to_location else "a storage place"
            label = "Moved in the embryo bank" if move.from_location_id else "Placed in the embryo bank"
            detail = f"From {move.from_location.label} to {where}" if move.from_location else where
            out.append(_event("bank_move", move.moved_on, label, move.move_id, detail, "info"))
        thaw = db.query(EmbryoThaw).filter(EmbryoThaw.embryo_id == embryo.embryo_id,
                                           EmbryoThaw.organization_id == org_id).first()
        if thaw:
            source = f"from {thaw.from_location.label}" if thaw.from_location else None
            survived = "survived the thaw" if thaw.survived else "did not survive the thaw (discarded)"
            out.append(_event("thaw", thaw.thawed_at.date(), "Embryo thawed", thaw.thaw_id,
                              "; ".join(p for p in (survived, source) if p), "info" if thaw.survived else "danger"))

    et = f"ET {transfer.et_number}" if transfer.et_number is not None else f"Transfer record {transfer.transfer_id}"
    out.append(_event("transfer", transfer.et_date, f"Embryo transfer ({et})", transfer.transfer_id,
                      " · ".join(p for p in (f"{embryo.fresh_or_frozen} embryo" if embryo and embryo.fresh_or_frozen else None,
                                             f"CL {decimal_text(transfer.cl_measure_mm)} mm" if transfer.cl_measure_mm is not None else None)
                                 if p) or None, "info"))

    checks = (db.query(PregnancyCheck).filter(PregnancyCheck.transfer_id == transfer.transfer_id,
                                              PregnancyCheck.organization_id == org_id)
              .order_by(PregnancyCheck.check_date, PregnancyCheck.check_id).all())
    for check in checks:
        details = [check.method, f"day {check.days_post_transfer} after the transfer" if check.days_post_transfer
                   is not None else None]
        out.append(_event("pregnancy_check", check.check_date,
                          f"Pregnancy check: {RESULT_TEXT.get(check.result, check.result)}", check.check_id,
                          " · ".join(d for d in details if d) or None, RESULT_TONE.get(check.result, "neutral")))
    # SRS FR4.24 (Phase 4d): pregnant at one check and open at a later one is a loss between them; the earlier
    # result stays as recorded. Only entered checks count: the imported PC1/PC2 pairs are review flags (FR2.48). A
    # later "Lost" check names the loss itself, so only Open adds an event.
    loss = pregnancy_course.lost_between((c.check_date, c.result) for c in checks)
    if loss is not None and loss["ended_as"] == "Open":
        out.append(_event("loss_between_checks", loss["ended_on"], "Pregnancy lost between checks", transfer.transfer_id,
                          f"pregnant on {loss['pregnant_on']}, {RESULT_TEXT.get(loss['ended_as'], loss['ended_as']).lower()} "
                          f"on {loss['ended_on']}", "danger"))
    if not checks:  # older records carry their checks only on the transfer
        for number, when, result in ((1, transfer.pc1_date, transfer.pc1_result), (2, transfer.pc2_date, transfer.pc2_result)):
            if when or result:
                out.append(_event("pregnancy_check", when, f"Pregnancy check {number}: "
                                  f"{RESULT_TEXT.get(result, result) if result else 'result not recorded'}",
                                  transfer.transfer_id, tone=RESULT_TONE.get(result, "pending")))

    if transfer.follow_up_lost_on:
        from app.services.transfer_labels import FAILED_TEXT, failed

        if failed(transfer):  # DEC-186: the embryo was not deposited
            out.append(_event("failed_transfer", transfer.follow_up_lost_on, FAILED_TEXT, transfer.transfer_id,
                              transfer.follow_up_lost_note or "", "warning"))
        else:
            out.append(_event("lost_to_follow_up", transfer.follow_up_lost_on, "Lost to follow-up", transfer.transfer_id,
                              " · ".join(p for p in (transfer.follow_up_lost_reason, transfer.follow_up_lost_note) if p),
                              "warning"))

    calvings = (db.query(CalvingRecord).filter(CalvingRecord.transfer_id == transfer.transfer_id,
                                               CalvingRecord.organization_id == org_id).all())
    for calving in calvings:
        label, tone = CALVING_TEXT.get(calving.outcome, (f"Outcome: {calving.outcome}", "neutral"))
        details = [f"written \"{calving.recorded_as}\"" if calving.recorded_as and calving.calving_date is None else None,
                   calving.calf_sex and f"calf {calving.calf_sex.lower()}",
                   f"{decimal_text(calving.calf_weight_kg)} kg" if calving.calf_weight_kg is not None else None,
                   f"{calving.gestation_days} days of gestation" if calving.gestation_days else None]
        out.append(_event("calving", calving.calving_date, label, calving.calving_id,
                          " · ".join(d for d in details if d) or None, tone))
    if not calvings and metadata is not None:  # an import that kept the outcome only in the case record
        for field, label in (("pregnancy_loss_date", "Pregnancy loss recorded"), ("calving_date", "Calving recorded")):
            value = (metadata.data or {}).get(field)
            if value:
                out.append(_event(field, date.fromisoformat(value), label, transfer.transfer_id,
                                  tone="danger" if "loss" in field else "positive"))

    dated = sorted((e for e in out if e["date"]), key=lambda e: e["date"])
    return dated + [e for e in out if not e["date"]]


def flags(db: Session, transfer_id: int, org_id: int) -> list[dict]:
    from app.services.review_flags import KIND_TEXT

    rows = (db.query(ReviewFlag).filter(ReviewFlag.transfer_id == transfer_id, ReviewFlag.organization_id == org_id)
            .order_by(ReviewFlag.status == "Closed", ReviewFlag.flag_id).all())
    return [{"flag_id": f.flag_id, "kind": f.kind, "kind_text": KIND_TEXT.get(f.kind, f.kind.replace("_", " ")),
             "detail": f.detail, "status": f.status, "answer": f.answer, "action_taken": f.action_taken,
             "not_an_issue": f.not_an_issue} for f in rows]
