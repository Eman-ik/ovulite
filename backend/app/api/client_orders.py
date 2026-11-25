"""Client orders (SRS FR2.53 to FR2.58, §3.12.9; migrations 025 and 034; demo critical path step 6, DEC-107, DEC-108).

Staff read orders, their pairings and their progress; only administrators create or change them, link the transfers
and inseminations that serve a line, and read the order's terms (FR2.58). Viewers reach none of it (the router is
for staff). Every query filters the caller's organization: the mixin does not.

Progress is computed from the linked records (``app/services/order_progress.py``); no figure is typed in. States
follow §3.12.9: New, In progress (on the first line or linked record), Completed (only when the delivered pregnancies
reach the number ordered, under a recorded definition), Cancelled (with a reason). A Completed order returns to In
progress only as a correction, with its reason kept (FR2.46).
"""
import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.client import Client
from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.donor import Donor
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.insemination import InseminationCycle
from app.models.sire import Sire
from app.models.user import User
from app.schemas.client_order import (
    ClientOrderCreate, ClientOrderUpdate, InseminationLink, OrderDetail, OrderLineCreate, OrderLineUpdate, OrderSummary,
    TransferLink,
)
from app.schemas.common import PaginatedResponse
from app.services import order_progress
from app.services.corrections import CORRECTION_REASON, note_corrections
from app.services.update_rules import checked_changes
from app.services.versions import EXPECTED_VERSION, check_version

router = APIRouter()
ADMIN_ONLY = require_role(*ADMIN_ROLES)
OPEN = ("New", "In progress")
# SRS §3.12.9. Completed -> In progress is a correction and needs a reason; Cancelled is final.
TRANSITIONS = {"New": {"In progress", "Cancelled"}, "In progress": {"Completed", "Cancelled"},
               "Completed": {"In progress"}, "Cancelled": set()}


# ── Reading ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def _fields(order: ClientOrder, user: User, line_count: int) -> dict:
    d = {col.name: getattr(order, col.name) for col in order.__table__.columns}
    if user.role not in ADMIN_ROLES:
        d["terms_recorded"] = None  # the terms and any prices in them are for administrators only (FR2.58)
    d["client_name"] = order.client.name if order.client else None
    d["line_count"] = line_count
    return d


def _summary(db: Session, order: ClientOrder, user: User) -> dict:
    p = order_progress.progress(db, order, user.organization_id)
    summary = {k: v for k, v in p.items() if k not in ("lines", "embryos_in_storage", "differences")}
    summary.update(embryos_in_storage=len(p["embryos_in_storage"]), differences=len(p["differences"]))
    return {**_fields(order, user, len(p["lines"])), "progress": summary}


def _detail(db: Session, order: ClientOrder, user: User) -> dict:
    p = order_progress.progress(db, order, user.organization_id)
    lines = {line.line_id: line for line in db.query(ClientOrderLine).filter(
        ClientOrderLine.order_id == order.order_id, ClientOrderLine.organization_id == user.organization_id)}
    donor_ids = {line.donor_id for line in lines.values()} - {None}
    sire_ids = {line.sire_id for line in lines.values()} - {None}
    tags = dict(db.query(Donor.donor_id, Donor.tag_id).filter(Donor.donor_id.in_(donor_ids),
                                                             Donor.organization_id == user.organization_id)) \
        if donor_ids else {}
    names = dict(db.query(Sire.sire_id, Sire.name).filter(Sire.sire_id.in_(sire_ids),
                                                         Sire.organization_id == user.organization_id)) \
        if sire_ids else {}
    answers = []
    for computed in p.pop("lines"):
        line = lines[computed["line_id"]]
        answers.append({**{col.name: getattr(line, col.name) for col in line.__table__.columns},
                        "donor_tag": tags.get(line.donor_id), "sire_name": names.get(line.sire_id), **computed})
    return {**_fields(order, user, len(answers)), "progress": p, "lines": answers}


def _order(db: Session, order_id: int, user: User) -> ClientOrder:
    order = db.query(ClientOrder).filter(ClientOrder.order_id == order_id,
                                         ClientOrder.organization_id == user.organization_id).first()
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found in your organization")
    return order


def _line(db: Session, line_id: int, user: User) -> ClientOrderLine:
    line = db.query(ClientOrderLine).filter(ClientOrderLine.line_id == line_id,
                                            ClientOrderLine.organization_id == user.organization_id).first()
    if line is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order line not found in your organization")
    return line


def _line_name(line: ClientOrderLine) -> str:
    return f"line {line.line_number}" if line.line_number is not None else f"line record {line.line_id}"


def _open(order: ClientOrder, what: str) -> None:
    if order.status not in OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"This order is {order.status}: {what} only on an order that is New or In progress"
                            + (". Reopen it first, as a correction with its reason." if order.status == "Completed"
                               else "."))


def _started(order: ClientOrder) -> None:
    """New -> In progress on the first line or linked record (§3.12.9)."""
    if order.status == "New":
        order.status = "In progress"


@router.get("/", response_model=PaginatedResponse[OrderSummary])
def list_orders(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(25, ge=1, le=100),
    client_id: Optional[int] = Query(None),
    order_status: Optional[str] = Query(None, alias="status", max_length=20),
    search: Optional[str] = Query(None, max_length=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(ClientOrder).filter(ClientOrder.organization_id == current_user.organization_id)
    if client_id is not None:
        q = q.filter(ClientOrder.client_id == client_id)
    if order_status:
        q = q.filter(ClientOrder.status == order_status)
    if search:
        like = f"%{search.strip()}%"
        q = q.join(Client, Client.client_id == ClientOrder.client_id).filter(
            Client.organization_id == current_user.organization_id,
            ClientOrder.code.ilike(like) | Client.name.ilike(like))
    total = q.count()
    rows = (q.order_by(ClientOrder.order_date.desc().nulls_last(), ClientOrder.order_id.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    return PaginatedResponse(items=[_summary(db, o, current_user) for o in rows], total=total, page=page,
                             page_size=page_size, pages=math.ceil(total / page_size) if total else 0)


@router.get("/{order_id}", response_model=OrderDetail)
def get_order(order_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _detail(db, _order(db, order_id, current_user), current_user)


# ── Orders ───────────────────────────────────────────────────────────────────────────────────────────────────────────

def _code_free(db: Session, code: Optional[str], user: User, order_id: Optional[int] = None) -> None:
    if not code:
        return
    q = db.query(ClientOrder.order_id).filter(ClientOrder.organization_id == user.organization_id,
                                              ClientOrder.code == code)
    if order_id is not None:
        q = q.filter(ClientOrder.order_id != order_id)
    if q.first():
        raise HTTPException(status.HTTP_409_CONFLICT, f"Another order already has the code {code}")


@router.post("/", response_model=OrderDetail, status_code=status.HTTP_201_CREATED)
def create_order(payload: ClientOrderCreate, db: Session = Depends(get_db), current_user: User = Depends(ADMIN_ONLY)):
    _code_free(db, payload.code, current_user)
    order = ClientOrder(**payload.model_dump(), status="New", organization_id=current_user.organization_id)
    db.add(order)
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


@router.put("/{order_id}", response_model=OrderDetail)
def update_order(order_id: int, payload: ClientOrderUpdate, version: int | None = EXPECTED_VERSION,
                 reason: Optional[str] = CORRECTION_REASON, db: Session = Depends(get_db),
                 current_user: User = Depends(ADMIN_ONLY)):
    order = _order(db, order_id, current_user)
    check_version(db, order, version)
    changes = checked_changes(order, payload, ClientOrderCreate)
    new_status = changes.pop("status", None)
    cancel_reason = changes.pop("cancel_reason", None)
    if "code" in changes:
        _code_free(db, changes["code"], current_user, order_id)
    reopening = order.status == "Completed" and new_status == "In progress"
    # A recorded date changes only with a reason; so does reopening a Completed order (§3.12.9, FR2.46).
    note_corrections(db, order, changes, reason, current_user,
                     also={"status": (order.status, new_status)} if reopening else None)
    for name, value in changes.items():
        setattr(order, name, value)

    if new_status and new_status != order.status:
        if new_status not in TRANSITIONS[order.status]:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"An order cannot go from {order.status} to {new_status} (SRS §3.12.9)")
        if new_status == "Cancelled":
            if not (cancel_reason or order.cancel_reason):
                raise HTTPException(422, "Give the reason the order is cancelled")
            order.cancel_reason = cancel_reason or order.cancel_reason
        if new_status == "Completed":
            p = order_progress.progress(db, order, current_user.organization_id)
            if p["delivered"] is None:
                raise HTTPException(status.HTTP_409_CONFLICT, "The order cannot be completed: what counts as a "
                                    "delivered pregnancy is not recorded for it. Set it first.")
            if order.pregnancies_ordered is None or p["delivered"] < order.pregnancies_ordered:
                raise HTTPException(status.HTTP_409_CONFLICT,
                                    f"The order cannot be completed: {p['delivered']} delivered of "
                                    f"{order.pregnancies_ordered if order.pregnancies_ordered is not None else 'an unrecorded number'}"
                                    " ordered, under its definition.")
        order.status = new_status
    elif cancel_reason is not None:
        if order.status != "Cancelled":
            raise HTTPException(422, "A cancellation reason is given only when the order is cancelled")
        order.cancel_reason = cancel_reason
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


# ── Lines (pairings) ─────────────────────────────────────────────────────────────────────────────────────────────────

@router.post("/{order_id}/lines", response_model=OrderDetail, status_code=status.HTTP_201_CREATED)
def add_line(order_id: int, payload: OrderLineCreate, db: Session = Depends(get_db),
             current_user: User = Depends(ADMIN_ONLY)):
    order = _order(db, order_id, current_user)
    _open(order, "lines are added")
    values = payload.model_dump()
    if values["line_number"] is None:
        last = db.query(func.max(ClientOrderLine.line_number)).filter(ClientOrderLine.order_id == order_id).scalar()
        values["line_number"] = (last or 0) + 1
    elif db.query(ClientOrderLine.line_id).filter(ClientOrderLine.order_id == order_id,
                                                  ClientOrderLine.line_number == values["line_number"]).first():
        raise HTTPException(status.HTTP_409_CONFLICT, f"The order already has a line {values['line_number']}")
    db.add(ClientOrderLine(**values, order_id=order_id, organization_id=current_user.organization_id))
    _started(order)
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


@router.put("/lines/{line_id}", response_model=OrderDetail)
def update_line(line_id: int, payload: OrderLineUpdate, version: int | None = EXPECTED_VERSION,
                reason: Optional[str] = CORRECTION_REASON, db: Session = Depends(get_db),
                current_user: User = Depends(ADMIN_ONLY)):
    line = _line(db, line_id, current_user)
    check_version(db, line, version)
    order = _order(db, line.order_id, current_user)
    if order.status == "Cancelled":
        raise HTTPException(status.HTTP_409_CONFLICT, "This order is Cancelled; its lines are kept as they are")
    changes = checked_changes(line, payload, OrderLineCreate)
    if changes.get("line_number") not in (None, line.line_number) and db.query(ClientOrderLine.line_id).filter(
            ClientOrderLine.order_id == line.order_id, ClientOrderLine.line_number == changes["line_number"]).first():
        raise HTTPException(status.HTTP_409_CONFLICT, f"The order already has a line {changes['line_number']}")
    if changes.get("purpose") and changes["purpose"] != line.purpose:
        _purpose_fits(db, line, changes["purpose"], current_user)
    note_corrections(db, line, changes, reason, current_user)  # a recorded donor or sire changes only with a reason
    for name, value in changes.items():
        setattr(line, name, value)
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


def _purpose_fits(db: Session, line: ClientOrderLine, purpose: str, user: User) -> None:
    other = ETTransfer if purpose == "Insemination" else InseminationCycle
    if db.query(other).filter(other.order_line_id == line.line_id, other.organization_id == user.organization_id)\
            .execution_options(include_voided=True).first():
        raise HTTPException(status.HTTP_409_CONFLICT, f"{_line_name(line).capitalize()} has "
                            f"{'transfers' if other is ETTransfer else 'inseminations'} linked; it cannot be for "
                            f"{purpose.lower()} only")


@router.delete("/lines/{line_id}", response_model=OrderDetail)
def delete_line(line_id: int, db: Session = Depends(get_db), current_user: User = Depends(ADMIN_ONLY)):
    line = _line(db, line_id, current_user)
    order = _order(db, line.order_id, current_user)
    _open(order, "lines are removed")
    if line.source_reference:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"{_line_name(line).capitalize()} comes from the order sheets; it is kept as their record")
    # A count that guards a delete includes voided records (migration 026).
    for model, what in ((ETTransfer, "transfers"), (InseminationCycle, "inseminations"), (Embryo, "embryos")):
        if db.query(model).filter(model.order_line_id == line_id, model.organization_id == current_user.organization_id)\
                .execution_options(include_voided=True).first():
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"{_line_name(line).capitalize()} has {what} linked; remove those links first")
    db.delete(line)
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


# ── Links: the transfers and inseminations that serve a line (FR2.55) ───────────────────────────────────────────────

def _check_client(record_client_id: Optional[int], order: ClientOrder, what: str) -> None:
    if record_client_id is not None and record_client_id != order.client_id:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{what} is recorded for another client than this order's")


def _already_linked(db: Session, line_id: Optional[int], user: User, what: str) -> None:
    other = db.query(ClientOrderLine).filter(ClientOrderLine.line_id == line_id,
                                             ClientOrderLine.organization_id == user.organization_id).first()
    where = f"order {other.order.code or other.order_id}, {_line_name(other)}" if other else "another order line"
    raise HTTPException(status.HTTP_409_CONFLICT,
                        f"{what} already counts toward {where}. Remove it there first: it counts toward one line "
                        "only (FR2.55).")


@router.post("/lines/{line_id}/transfers", response_model=OrderDetail)
def link_transfer(line_id: int, payload: TransferLink, db: Session = Depends(get_db),
                  current_user: User = Depends(ADMIN_ONLY)):
    line = _line(db, line_id, current_user)
    order = _order(db, line.order_id, current_user)
    _open(order, "transfers are linked")
    transfer = db.query(ETTransfer).filter(ETTransfer.transfer_id == payload.transfer_id,
                                           ETTransfer.organization_id == current_user.organization_id).first()
    if transfer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transfer not found in your organization")
    what = f"ET {transfer.et_number}" if transfer.et_number is not None else f"Transfer record {transfer.transfer_id}"
    if line.purpose == "Insemination":
        raise HTTPException(422, f"{_line_name(line).capitalize()} is for insemination; a transfer does not serve it")
    if transfer.order_line_id not in (None, line_id):
        _already_linked(db, transfer.order_line_id, current_user, what)
    _check_client(transfer.client_id, order, what)
    transfer.order_line_id = line_id
    _started(order)
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


@router.delete("/lines/{line_id}/transfers/{transfer_id}", response_model=OrderDetail)
def unlink_transfer(line_id: int, transfer_id: int, db: Session = Depends(get_db),
                    current_user: User = Depends(ADMIN_ONLY)):
    line = _line(db, line_id, current_user)
    order = _order(db, line.order_id, current_user)
    _open(order, "links are removed")
    transfer = db.query(ETTransfer).filter(ETTransfer.transfer_id == transfer_id, ETTransfer.order_line_id == line_id,
                                           ETTransfer.organization_id == current_user.organization_id).first()
    if transfer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That transfer is not linked to this line")
    transfer.order_line_id = None
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


@router.post("/lines/{line_id}/inseminations", response_model=OrderDetail)
def link_insemination(line_id: int, payload: InseminationLink, db: Session = Depends(get_db),
                      current_user: User = Depends(ADMIN_ONLY)):
    line = _line(db, line_id, current_user)
    order = _order(db, line.order_id, current_user)
    _open(order, "inseminations are linked")
    cycle = db.query(InseminationCycle).filter(InseminationCycle.cycle_id == payload.cycle_id,
                                               InseminationCycle.organization_id == current_user.organization_id).first()
    if cycle is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Insemination not found in your organization")
    what = f"Insemination {cycle.code or cycle.cycle_id}"
    if line.purpose == "Embryo transfer":
        raise HTTPException(422, f"{_line_name(line).capitalize()} is for embryo transfer; an insemination does not "
                                 "serve it")
    if cycle.decision != "Inseminated":
        raise HTTPException(422, f"{what} records no insemination ({cycle.decision}); it cannot serve an order")
    if cycle.order_line_id not in (None, line_id):
        _already_linked(db, cycle.order_line_id, current_user, what)
    _check_client(cycle.client_id, order, what)
    cycle.order_line_id = line_id
    _started(order)
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


@router.delete("/lines/{line_id}/inseminations/{cycle_id}", response_model=OrderDetail)
def unlink_insemination(line_id: int, cycle_id: int, db: Session = Depends(get_db),
                        current_user: User = Depends(ADMIN_ONLY)):
    line = _line(db, line_id, current_user)
    order = _order(db, line.order_id, current_user)
    _open(order, "links are removed")
    cycle = db.query(InseminationCycle).filter(InseminationCycle.cycle_id == cycle_id,
                                               InseminationCycle.order_line_id == line_id,
                                               InseminationCycle.organization_id == current_user.organization_id).first()
    if cycle is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That insemination is not linked to this line")
    cycle.order_line_id = None
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)
