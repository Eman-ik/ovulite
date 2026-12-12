"""Recipients prepared for an order (owner, 12 December 2026; DEC-184, the review's P1 phase 4).

A recipient is prepared for an order by an evaluation recorded for one of its lines (`recipient_evaluations.order_line_id`,
migration 067) and by a planned transfer of one of the order's embryos (the plan's order is its embryo's: no column of its
own). Both are worked out from the records, never stored on the order. An order that asks for a recipient breed takes
only recipients of that breed (a recipient whose breed is not recorded is not refused: the records cannot say), for an
evaluation, a plan and a transfer alike (`order_handoffs.check_recipient_breed`). Matching opens on the order: its own
embryos, its breed, and the recipients evaluated for it (`for_matching`).
"""

from __future__ import annotations

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.planned_transfer import PlannedTransfer
from app.models.recipient import Recipient
from app.models.recipient_evaluation import RecipientEvaluation

OPEN = ("New", "In progress")
USABLE = ("Transferable", "Frozen", "Thawed")  # matching.USABLE (a test holds them equal): no import of the model here


def name(order: ClientOrder) -> str:
    return order.code or f"Order {order.order_id}"


def breed_refusal(order: Optional[ClientOrder], recipient: Optional[Recipient]) -> Optional[str]:
    """Why this recipient does not fit the order's recipient breed, or None (none asked for, or hers not recorded)."""
    if order is None or recipient is None or not order.recipient_breed or not recipient.breed:
        return None
    if recipient.breed.strip().casefold() == order.recipient_breed.strip().casefold():
        return None
    return f"{name(order)} asks for {order.recipient_breed} recipients; recipient {recipient.tag_id} is {recipient.breed}"


def check_evaluation_line(db: Session, organization_id: int, line_id: Optional[int], recipient: Recipient) -> None:
    """An evaluation may be recorded for an order line: one of an open order, for embryo transfer, and a recipient of the
    breed the order asks for. It does not start the order: preparing a recipient is not the order's first work."""
    if line_id is None:
        return
    line = db.query(ClientOrderLine).filter(ClientOrderLine.line_id == line_id,
                                            ClientOrderLine.organization_id == organization_id).first()
    if line is None:
        raise HTTPException(422, "order_line_id does not identify an order line in your organization")
    order = line.order
    if order.status not in OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{name(order)} is {order.status}: a recipient is prepared only "
                                                      "for an order that is New or In progress")
    if line.purpose == "Insemination":
        raise HTTPException(422, f"Line {line.line_number} of {name(order)} is for insemination: it takes no recipient")
    refusal = breed_refusal(order, recipient)
    if refusal:
        raise HTTPException(422, refusal)


def order_code_of_line(db: Session, line_id: Optional[int]) -> Optional[str]:
    if line_id is None:
        return None
    line = db.get(ClientOrderLine, line_id)
    return name(line.order) if line is not None and line.order is not None else None


def _line_ids(order: ClientOrder) -> list[int]:
    return [line.line_id for line in order.lines]


def prepared(db: Session, order: ClientOrder) -> list[dict]:
    """Each recipient prepared for the order: her latest evaluation for it and her plan with one of its embryos (open or
    carried out), by tag. A cancelled plan is left out: it no longer prepares her."""
    lines = _line_ids(order)
    if not lines:
        return []
    org = order.organization_id
    rows: dict[int, dict] = {}

    def row(recipient: Recipient) -> dict:
        return rows.setdefault(recipient.recipient_id, {
            "recipient_id": recipient.recipient_id, "tag": recipient.tag_id, "breed": recipient.breed,
            "farm": recipient.farm_location, "evaluation": None, "plan": None})

    evaluations = (db.query(RecipientEvaluation).options(joinedload(RecipientEvaluation.recipient))
                   .filter(RecipientEvaluation.organization_id == org, RecipientEvaluation.order_line_id.in_(lines))
                   .order_by(RecipientEvaluation.evaluation_date, RecipientEvaluation.evaluation_id).all())
    for e in evaluations:  # the latest wins
        row(e.recipient)["evaluation"] = {
            "evaluation_id": e.evaluation_id, "evaluated_on": e.evaluation_date, "eligibility": e.eligibility,
            "cl_mm": float(e.cl_diameter_mm) if e.cl_diameter_mm is not None else None,
            "bcs": float(e.body_condition_score) if e.body_condition_score is not None else None}
    plans = (db.query(PlannedTransfer).options(joinedload(PlannedTransfer.recipient))
             .join(Embryo, Embryo.embryo_id == PlannedTransfer.embryo_id)
             .filter(PlannedTransfer.organization_id == org, PlannedTransfer.status.in_(("Planned", "Done")),
                     Embryo.order_line_id.in_(lines))
             .order_by(PlannedTransfer.planned_date, PlannedTransfer.planned_id).all())
    for p in plans:
        row(p.recipient)["plan"] = {"planned_id": p.planned_id, "planned_on": p.planned_date, "embryo_id": p.embryo_id,
                                    "status": p.status, "transfer_id": p.transfer_id}
    return sorted(rows.values(), key=lambda r: r["tag"] or "")


def for_matching(db: Session, order: ClientOrder) -> dict:
    """What Matching opens with for this order: its embryos that can be matched, its recipient breed, and the active
    recipients evaluated for it."""
    lines = _line_ids(order)
    embryos = [] if not lines else [e for (e,) in db.query(Embryo.embryo_id).filter(
        Embryo.organization_id == order.organization_id, Embryo.order_line_id.in_(lines), Embryo.status.in_(USABLE))]
    evaluated = [] if not lines else [r for (r,) in (
        db.query(RecipientEvaluation.recipient_id).join(Recipient, Recipient.recipient_id == RecipientEvaluation.recipient_id)
        .filter(RecipientEvaluation.organization_id == order.organization_id, RecipientEvaluation.order_line_id.in_(lines),
                Recipient.active.is_(True)).distinct())]
    return {"order_id": order.order_id, "code": name(order), "status": order.status, "recipient_breed": order.recipient_breed,
            "embryo_ids": sorted(embryos), "recipient_ids": sorted(evaluated)}
