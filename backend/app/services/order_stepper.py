"""Where each line of an order stands, step by step, with when and who (the review's item 14, DEC-189).

An embryo-transfer line goes Order, OPU, IVM and IVF, Embryos, Transfer, First check, Second check, Handover; an
insemination line goes Order, Insemination, First check, Second check, Handover. Every step is worked out from the
line's own records (never stored): done when a record shows it, "now" for the first step not done yet, then waiting.
A step that the records end with nothing to go on (no usable oocyte, no embryo, no pregnancy to confirm) is "ended",
and says so. The day is the step's first record's (an embryo's is its freezing; the checks' and the handover's the latest); who comes from the audit
trail, as the order's history (`order_deliveries.history()`); a record imported without an actor has no who.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.embryo_observation import EmbryoObservation
from app.models.et_transfer import ETTransfer
from app.models.insemination import InseminationCycle
from app.models.ivf_batch import IVFBatch
from app.models.ivm_batch import IVMBatch
from app.models.opu_session import OPUSession
from app.services import order_follow_up, order_progress
from app.services.order_deliveries import _creators, plural

ENDED_ORDER = ("Completed", "Closed", "Cancelled")


def _step(key: str, label: str, state: str = "waiting", on: Optional[date] = None, who: Optional[str] = None,
          detail: Optional[str] = None) -> dict:
    return {"key": key, "label": label, "state": state, "on": on, "who": who, "detail": detail}


def steps(db: Session, order: ClientOrder, org: int) -> list[dict]:
    lines = (db.query(ClientOrderLine).filter(ClientOrderLine.order_id == order.order_id,
                                              ClientOrderLine.organization_id == org)
             .order_by(ClientOrderLine.line_number, ClientOrderLine.line_id).all())
    progress = {line["line_id"]: line for line in order_progress.progress(db, order, org)["lines"]}
    created_by = _creators(db, org, "client_order", [order.order_id]).get(order.order_id)
    out = []
    for line in lines:
        insemination = line.purpose == "Insemination"
        first = _step("order", "Order", "done", order.order_date or (order.created_at.date() if order.created_at else None),
                      created_by, order.code)
        work = _insemination_steps(db, org, line) if insemination else _lab_steps(db, org, line)
        rows = progress.get(line.line_id, {}).get("records", [])
        out.append({"line_id": line.line_id, "line_number": line.line_number,
                    "steps": _ordered([first, *work, *_check_steps(rows)], order.status)})
    return out


def _ordered(found: list[dict], status: str) -> list[dict]:
    """The first step not done or ended is "now", unless the order has ended; the rest wait."""
    if status in ENDED_ORDER:
        return found
    for step in found:
        if step["state"] in ("done", "ended"):
            continue
        if step["state"] == "waiting":
            step["state"] = "now"
        break
    return found


def _lab_steps(db: Session, org: int, line: ClientOrderLine) -> list[dict]:
    sessions = (db.query(OPUSession).filter(OPUSession.organization_id == org, OPUSession.order_line_id == line.line_id)
                .order_by(OPUSession.opu_date, OPUSession.opu_id).all())
    batches = (db.query(IVFBatch).filter(IVFBatch.organization_id == org, IVFBatch.order_line_id == line.line_id)
               .order_by(IVFBatch.ivf_date, IVFBatch.ivf_batch_id).all())
    embryos = (db.query(Embryo).filter(Embryo.organization_id == org, Embryo.order_line_id == line.line_id)
               .order_by(Embryo.created_at, Embryo.embryo_id).all())
    transfers = (db.query(ETTransfer).filter(ETTransfer.organization_id == org, ETTransfer.order_line_id == line.line_id)
                 .order_by(ETTransfer.et_date, ETTransfer.transfer_id).all())

    opu = _step("opu", "OPU")
    if sessions:
        made = _creators(db, org, "opu_session", [s.opu_id for s in sessions])
        counted = [s.oocytes_recovered for s in sessions if s.oocytes_recovered is not None]
        # A blank count is not 0 (DEC-180): say what is recorded.
        oocytes = (f"{plural(sum(counted), 'oocyte')} recovered" if len(counted) == len(sessions)
                   else "oocytes not recorded" if not counted
                   else f"{plural(sum(counted), 'oocyte')} recovered where recorded")
        opu.update(state="done", on=sessions[0].opu_date, who=made.get(sessions[0].opu_id),
                   detail=f"{plural(len(sessions), 'session')}, {oocytes}")

    ivf = _step("ivf", "IVM and IVF")
    session_ids = [s.opu_id for s in sessions]
    if batches:
        made = _creators(db, org, "ivf_batch", [b.ivf_batch_id for b in batches])
        ivf.update(state="done", on=batches[0].ivf_date, who=made.get(batches[0].ivf_batch_id),
                   detail="1 IVF batch" if len(batches) == 1 else f"{len(batches)} IVF batches")
    elif sessions and set(session_ids) <= order_follow_up.no_usable_oocytes(db, org, session_ids):
        ivf.update(state="ended", detail="No usable oocyte from the OPU")
    elif sessions:
        matured = (db.query(IVMBatch).filter(IVMBatch.organization_id == org, IVMBatch.opu_id.in_(session_ids))
                   .order_by(IVMBatch.ivm_date, IVMBatch.ivm_batch_id).first())
        if matured:
            ivf.update(detail="IVM recorded; IVF to record")

    found = _step("embryos", "Embryos")
    if embryos:
        made = _creators(db, org, "embryo", [embryos[0].embryo_id])
        # An embryo's own day is its first look or its freezing (the day it was typed in is not its day);
        # with neither, the step says so rather than borrow another record's day.
        looked = (db.query(func.min(EmbryoObservation.observation_date))
                  .filter(EmbryoObservation.organization_id == org,
                          EmbryoObservation.embryo_id.in_([e.embryo_id for e in embryos])).scalar())
        days = [d for d in [looked, *(e.freezing_date for e in embryos)] if d]
        found.update(state="done", on=min(days) if days else None, who=made.get(embryos[0].embryo_id),
                     detail=plural(len(embryos), "embryo") + ("" if days else ", day not recorded"))
    elif batches and {b.ivf_batch_id for b in batches} <= order_follow_up.no_embryos(db, org,
                                                                                     [b.ivf_batch_id for b in batches]):
        found.update(state="ended", detail="No embryo from the IVF")

    transfer = _step("transfer", "Transfer")
    if transfers:
        made = _creators(db, org, "et_transfer", [transfers[0].transfer_id])
        transfer.update(state="done", on=transfers[0].et_date, who=made.get(transfers[0].transfer_id),
                        detail=plural(len(transfers), "transfer"))
    return [opu, ivf, found, transfer]


def _insemination_steps(db: Session, org: int, line: ClientOrderLine) -> list[dict]:
    cycles = (db.query(InseminationCycle).filter(InseminationCycle.organization_id == org,
                                                 InseminationCycle.order_line_id == line.line_id)
              .order_by(InseminationCycle.insemination_date, InseminationCycle.cycle_id).all())
    step = _step("insemination", "Insemination")
    if cycles:
        made = _creators(db, org, "insemination_cycle", [cycles[0].cycle_id])
        step.update(state="done", on=cycles[0].insemination_date, who=made.get(cycles[0].cycle_id),
                    detail=plural(len(cycles), "cow") + " inseminated")
    return [step]


def _check_steps(rows: list[dict]) -> list[dict]:
    """The checks and the handover, from the line's records as the order's progress classifies them."""
    first, second, handover = (_step("first_check", "First check"), _step("second_check", "Second check"),
                               _step("handover", "Handover"))
    if not rows:
        return [first, second, handover]
    gone = ("failed", "lost_to_follow_up")
    judged = [r for r in rows if r["state"] in gone or r["pregnant_at_first"] or r["state"] in ("lost",)
              or r["detail"] != "No result yet"]
    pregnant = [r for r in rows if r["pregnant_at_first"]]
    if judged:
        first.update(state="done" if len(judged) == len(rows) else "waiting", on=_latest(judged, "first_check_on"),
                     detail=f"{len(judged)} of {len(rows)} checked, {len(pregnant)} pregnant")
    if len(judged) == len(rows) and not pregnant:
        second.update(state="ended", detail="No pregnancy to confirm")
        handover.update(state="ended", detail="Nothing to hand over")
        return [first, second, handover]
    confirmed = [r for r in pregnant if r["pregnant_at_second"]]
    second_done = [r for r in pregnant if r["pregnant_at_second"] or r["state"] in ("lost", "lost_to_follow_up")]
    if second_done:
        second.update(state="done" if len(second_done) == len(pregnant) and len(judged) == len(rows) else "waiting",
                      on=_latest(second_done, "second_check_on"), detail=f"{len(confirmed)} of {len(pregnant)} confirmed")
    handed = [r for r in rows if r.get("handed_over_on")]
    if handed:
        latest = max(r["handed_over_on"] for r in handed)
        handover.update(state="done" if len(handed) >= len(confirmed) else "waiting",
                        on=date.fromisoformat(latest), detail=f"{len(handed)} handed over")
    return [first, second, handover]


def _latest(rows: list[dict], key: str) -> Optional[date]:
    days = [r[key] for r in rows if r.get(key)]
    return date.fromisoformat(max(days)) if days else None
