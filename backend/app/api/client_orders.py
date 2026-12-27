"""Client orders (SRS FR2.53 to FR2.58, §3.12.9; migrations 025 and 034; demo critical path step 6, DEC-107, DEC-108).

Staff read orders, their pairings and their progress; only administrators create or change them, link the transfers
and inseminations that serve a line, and read the order's terms (FR2.58). Viewers reach none of it (the router is
for staff). Every query filters the caller's organization: the mixin does not.

Progress is computed from the linked records (``app/services/order_progress.py``); no figure is typed in. States
follow §3.12.9: New, In progress (started, DEC-173, or on the first linked record), Completed (only when the confirmed
pregnancies reach the number ordered, under a recorded definition, or by itself once those handed over to the client
do, DEC-175), Cancelled (with a reason). A Completed order returns to In progress only as a correction, with its
reason kept (FR2.46). A new order's definition is the second check (PC2) unless another is given (DEC-175).
"""
import math
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload

from app.auth.dependencies import ADMIN_ROLES, LAB_WRITE_ROLES, get_current_user, require_role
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
    ClientOrderCreate, ClientOrderUpdate, ClientTold, DeliveryCreate, DeliveryVoid, InseminationLink, LeftoverDiscard, OrderDetail,
    OrderHistory, OrderLineCreate, OrderSteps, OrderLineUpdate, OrderStart, OrderSummary, ShortfallChoice, TransferLink,
)
from app.schemas.common import PaginatedResponse
from app.services import (order_deliveries, order_embryos, order_ending, order_follow_up, order_next, order_progress,
                          order_recipients)
from app.services import order_spine, order_start, order_stepper, order_tracking
from app.services.corrections import CORRECTION_REASON, note_corrections
from app.services.update_rules import checked_changes
from app.services.versions import EXPECTED_VERSION, check_version

router = APIRouter()
ADMIN_ONLY = require_role(*ADMIN_ROLES)
OPEN = ("New", "In progress")
# SRS §3.12.9. Completed or Closed -> In progress is a correction and needs a reason; Cancelled is final. Closed
# (DEC-182): ended with fewer pregnancies delivered than ordered, the client accepting them.
TRANSITIONS = {"New": {"In progress", "Cancelled"}, "In progress": {"Completed", "Closed", "Cancelled"},
               "Completed": {"In progress"}, "Closed": {"In progress"}, "Cancelled": set()}


# ── Reading ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def _fields(order: ClientOrder, user: User, line_count: int) -> dict:
    d = {col.name: getattr(order, col.name) for col in order.__table__.columns}
    if user.role not in ADMIN_ROLES:
        d["terms_recorded"] = None  # the terms and any prices in them are for administrators only (FR2.58)
        d["tracking_code"] = None  # the client's tracking ID is shared by administrators only (DEC-191)
    d["client_name"] = order.client.name if order.client else None
    d["line_count"] = line_count
    d["first_work"] = order_start.kind_of(order.lines)
    person = order.assigned_to
    d["assigned_to_name"] = (person.full_name or person.username) if person else None
    return d


def _summary(order: ClientOrder, p: dict, next_step: Optional[dict], user: User) -> dict:
    summary = {k: v for k, v in p.items() if k not in ("lines", "embryos_in_storage", "differences", "deliveries")}
    summary.update(embryos_in_storage=len(p["embryos_in_storage"]), differences=len(p["differences"]))
    return {**_fields(order, user, len(p["lines"])), "progress": summary, "next_step": next_step}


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
    follow_up = order_follow_up.for_the_order(db, order, user, p, user.role in ADMIN_ROLES)  # DEC-176
    answers = []
    for computed in p.pop("lines"):
        line = lines[computed["line_id"]]
        answers.append({**{col.name: getattr(line, col.name) for col in line.__table__.columns},
                        "donor_tag": tags.get(line.donor_id), "sire_name": names.get(line.sire_id), **computed})
    ending = order_ending.open_embryos(db, order, user.organization_id) \
        if user.role in ADMIN_ROLES and order.status in OPEN else []  # DEC-182: decided when the order ends
    return {**_fields(order, user, len(answers)), "progress": p, "lines": answers, "follow_up": follow_up,
            "open_embryos": ending, "recipients": order_recipients.prepared(db, order),
            "embryos": order_embryos.of_order(db, order, user.organization_id)}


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
                            + (". Reopen it first, as a correction with its reason." if order.status in ("Completed", "Closed")
                               else "."))


def _started(order: ClientOrder) -> None:
    """New -> In progress on the first line or linked record (§3.12.9), its start kept (DEC-181)."""
    order_spine.begun(order)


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
    org = current_user.organization_id
    q = q.options(joinedload(ClientOrder.client), joinedload(ClientOrder.assigned_to), selectinload(ClientOrder.lines))
    rows = (q.order_by(ClientOrder.order_date.desc().nulls_last(), ClientOrder.order_id.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    progress = order_progress.progress_of(db, rows, org)  # the page's orders together (DEC-203)
    waits = order_next.of_orders(db, org, date.today(), rows, progress, current_user)
    return PaginatedResponse(items=[_summary(o, progress[o.order_id], waits.get(o.order_id), current_user) for o in rows],
                             total=total, page=page, page_size=page_size, pages=math.ceil(total / page_size) if total else 0)


class OpenLine(BaseModel):
    line_id: int
    order_id: int
    label: str  # "CO-2026-05, line 1"
    client_name: Optional[str]
    purpose: Optional[str]
    donor_tag: Optional[str]
    sire_name: Optional[str]
    # What the laboratory's and the transfer's forms fill from the order (DEC-174).
    donor_id: Optional[int] = None
    sire_id: Optional[int] = None
    donor_breed: Optional[str] = None
    sire_breed: Optional[str] = None
    recipient_breed: Optional[str] = None


@router.get("/open-lines", response_model=list[OpenLine])
def open_lines(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """The lines of orders that are New or In progress, not for insemination: what an OPU session or IVF batch can
    serve (DEC-172). Staff read them, as they read orders."""
    org = current_user.organization_id
    rows = (db.query(ClientOrderLine, ClientOrder, Client.name, Donor.tag_id, Sire.name)
            .join(ClientOrder, ClientOrder.order_id == ClientOrderLine.order_id)
            .join(Client, Client.client_id == ClientOrder.client_id)
            .outerjoin(Donor, Donor.donor_id == ClientOrderLine.donor_id)
            .outerjoin(Sire, Sire.sire_id == ClientOrderLine.sire_id)
            .filter(ClientOrderLine.organization_id == org, ClientOrder.organization_id == org,
                    Client.organization_id == org, ClientOrder.status.in_(OPEN),
                    (ClientOrderLine.purpose.is_(None)) | (ClientOrderLine.purpose != "Insemination"))
            .order_by(ClientOrder.order_id.desc(), ClientOrderLine.line_number, ClientOrderLine.line_id).all())
    return [OpenLine(line_id=line.line_id, order_id=order.order_id, client_name=client, purpose=line.purpose,
                     donor_tag=tag, sire_name=sire, donor_id=line.donor_id, sire_id=line.sire_id,
                     donor_breed=order.donor_breed, sire_breed=order.sire_breed, recipient_breed=order.recipient_breed,
                     label=f"{order.code or f'Order {order.order_id}'}, {_line_name(line)}")
            for line, order, client, tag, sire in rows]


@router.get("/{order_id}", response_model=OrderDetail)
def get_order(order_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _detail(db, _order(db, order_id, current_user), current_user)


@router.get("/{order_id}/history", response_model=OrderHistory)
def order_history(order_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """What happened to the order, from its records, with who recorded each (DEC-175). Staff read it, as the order."""
    order = _order(db, order_id, current_user)
    return {"order_id": order.order_id, "events": order_deliveries.history(db, order, current_user)}


@router.get("/{order_id}/steps", response_model=OrderSteps)
def order_steps(order_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Where each line stands, step by step, with when and who (DEC-189). Staff read it, as the order."""
    order = _order(db, order_id, current_user)
    return {"order_id": order.order_id, "lines": order_stepper.steps(db, order, current_user.organization_id)}


# ── Orders ───────────────────────────────────────────────────────────────────────────────────────────────────────────
# The code is the server's (CO-<year>-<nn>, app/services/order_codes.py); a new order sets up its client's animals and
# its lines (app/services/order_spine.py, DEC-172).

SET_UP = ("purpose", "new_breeds", "client_farm", "client_donors", "client_sires", "client_recipients")


@router.post("/", response_model=OrderDetail, status_code=status.HTTP_201_CREATED)
def create_order(payload: ClientOrderCreate, db: Session = Depends(get_db), current_user: User = Depends(ADMIN_ONLY)):
    org = current_user.organization_id
    values = payload.model_dump()
    setup = {name: values.pop(name) for name in SET_UP}
    if values["delivered_basis"] is None:  # DEC-175: the programme commits to a pregnancy confirmed at PC2
        values["delivered_basis"] = "Second check"
    if db.query(Client.client_id).filter(Client.client_id == payload.client_id, Client.organization_id == org).first() is None:
        raise HTTPException(422, "client_id does not identify a client in your organization")
    added = order_spine.add_breeds(db, org, setup["new_breeds"])  # the breeds the client brings (+ New breed)
    order = ClientOrder(**order_spine.check_breeds(db, org, values), status="New", organization_id=org)
    db.add(order)
    db.flush()
    for item in added:
        item.added_for_order_id = order.order_id
    order_spine.set_up(db, order, purpose=setup["purpose"], farm_written=setup["client_farm"],
                       donors=setup["client_donors"], sires=setup["client_sires"], recipients=setup["client_recipients"])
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
    close_reason = changes.pop("close_reason", None)
    changes.pop("embryo_fates", None)
    order_spine.add_breeds(db, current_user.organization_id, changes.pop("new_breeds", None) or [], order)
    order_spine.check_breeds(db, current_user.organization_id, changes, order)
    order_spine.check_breed_change(db, current_user.organization_id, order, changes)  # DEC-186: the work agrees
    if "planned_start_on" in changes or "assigned_to_id" in changes:  # DEC-173: a started order's plan, moved
        if order.started_by_id is None:  # begun by a record, an order has no plan to move (DEC-181)
            raise HTTPException(422, "The plan is set when the order is started (Start order)")
        if changes.get("planned_start_on", order.planned_start_on) is None:
            raise HTTPException(422, "A started order keeps its planned day")
        order_start.check_plan(db, order, changes.get("planned_start_on"), changes.get("assigned_to_id"))
    # A plan is moved, not corrected: no reason is asked for it (the audit trail keeps the change).
    plan = {name: changes.pop(name) for name in ("planned_start_on", "assigned_to_id") if name in changes}
    if changes.get("storage_months") == 0 and order.storage_months != 0:
        frozen = len(order_progress.progress(db, order, current_user.organization_id)["embryos_in_storage"])
        if frozen:
            raise HTTPException(status.HTTP_409_CONFLICT, f"{frozen} of this order's embryos are frozen in the bank: "
                                "storage cannot be 0 months (not frozen) while they are there")
    reopening = order.status in ("Completed", "Closed") and new_status == "In progress"
    # A recorded date changes only with a reason; so does reopening a Completed order (§3.12.9, FR2.46).
    note_corrections(db, order, changes, reason, current_user,
                     also={"status": (order.status, new_status)} if reopening else None)
    for name, value in {**changes, **plan}.items():
        setattr(order, name, value)

    if new_status and new_status != order.status:
        if order.status == "New" and new_status == "In progress":  # DEC-173: started with its plan, or by its work
            raise HTTPException(422, "Start the order with its first work's planned day (Start order); a record "
                                     "linked to its lines starts it too")
        if new_status not in TRANSITIONS[order.status]:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"An order cannot go from {order.status} to {new_status} (SRS §3.12.9)")
        if new_status == "Cancelled":
            if not (cancel_reason or order.cancel_reason):
                raise HTTPException(422, "Give the reason the order is cancelled")
            order.cancel_reason = cancel_reason or order.cancel_reason
        if new_status == "Closed":  # DEC-182: fewer delivered than ordered, accepted
            if not close_reason:
                raise HTTPException(422, "Give the reason the order is closed with fewer pregnancies than ordered")
            p = order_progress.progress(db, order, current_user.organization_id)
            if p["delivered"] is not None and order.pregnancies_ordered is not None \
                    and p["delivered"] >= order.pregnancies_ordered:
                raise HTTPException(status.HTTP_409_CONFLICT, f"{p['delivered']} delivered of "
                                    f"{order.pregnancies_ordered} ordered: the order is complete. Mark it completed.")
            order.close_reason = close_reason
        if new_status in order_ending.ENDINGS:  # DEC-182: its embryos still in the programme decided with it
            order_ending.end(db, order, new_status, cancel_reason or close_reason or order.cancel_reason or "",
                             payload.embryo_fates, current_user)
        if new_status == "Completed":
            order_ending.refuse_completing(db, order, current_user.organization_id)  # DEC-192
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
    elif close_reason is not None:
        if order.status != "Closed":
            raise HTTPException(422, "A closing reason is given only when the order is closed")
        order.close_reason = close_reason
    if payload.embryo_fates is not None and new_status not in order_ending.ENDINGS:
        raise HTTPException(422, "The embryos are decided only when the order is cancelled or closed")
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


@router.post("/{order_id}/tracking-code", response_model=OrderDetail)
def replace_tracking_code(order_id: int, version: int | None = EXPECTED_VERSION, db: Session = Depends(get_db),
                          current_user: User = Depends(ADMIN_ONLY)):
    """A new tracking ID for the client (DEC-191), when the old one went to the wrong person: the old one finds nothing
    from now on. Audited as an edit of the order."""
    order = _order(db, order_id, current_user)
    check_version(db, order, version)
    order_tracking.replace(order)
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


@router.post("/{order_id}/start", response_model=OrderDetail)
def start_order(order_id: int, payload: OrderStart, version: int | None = EXPECTED_VERSION,
                db: Session = Depends(get_db), current_user: User = Depends(ADMIN_ONLY)):
    """Start a New order (DEC-173): the day its first work (OPU, or insemination) is planned and, if chosen, whom it
    is for. It is In progress from then on, and its first work is on the worklist until a record serves it."""
    order = _order(db, order_id, current_user)
    check_version(db, order, version)
    order_start.start(db, order, payload.planned_start_on, payload.assigned_to_id, current_user)
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


# ── Handovers to the client (DEC-175) ─────────────────────────────────────────────────────────────────────────────────

@router.post("/{order_id}/deliveries", response_model=OrderDetail, status_code=status.HTTP_201_CREATED)
def hand_over(order_id: int, payload: DeliveryCreate, db: Session = Depends(get_db),
              current_user: User = Depends(ADMIN_ONLY)):
    """Record the order's confirmed pregnancies handed to the client on one day; the order is Completed once those
    handed over reach the number ordered."""
    order = _order(db, order_id, current_user)
    order_deliveries.hand_over(db, order, payload.transfer_ids, payload.cycle_ids, payload.delivered_on, payload.note,
                               current_user)
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


@router.post("/{order_id}/deliveries/{delivery_id}/void", response_model=OrderDetail)
def void_handover(order_id: int, delivery_id: int, payload: DeliveryVoid, db: Session = Depends(get_db),
                  current_user: User = Depends(ADMIN_ONLY)):
    """A handover recorded in error, voided with its reason (never deleted)."""
    order = _order(db, order_id, current_user)
    order_deliveries.void_handover(db, order, delivery_id, payload.reason, current_user)
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


# ── The order's follow-up (DEC-176) ─────────────────────────────────────────────────────────────────────────────────

@router.post("/{order_id}/shortfall", response_model=OrderDetail)
def choose_shortfall_plan(order_id: int, payload: ShortfallChoice, version: int | None = EXPECTED_VERSION,
                          db: Session = Depends(get_db), current_user: User = Depends(ADMIN_ONLY)):
    """How a shortfall is made up: the order's frozen embryos (the veterinarians thaw and transfer them) or another
    OPU on its day, for the person chosen (its IVF, embryos and transfer follow as hand-offs)."""
    order = _order(db, order_id, current_user)
    check_version(db, order, version)
    order_follow_up.choose(db, order, payload.plan, payload.opu_on, payload.for_id, current_user)
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


@router.post("/{order_id}/leftover/discard", response_model=OrderDetail)
def discard_leftovers(order_id: int, payload: LeftoverDiscard, db: Session = Depends(get_db),
                      current_user: User = Depends(require_role(*LAB_WRITE_ROLES))):
    """The laboratory discards the embryos left over on an order without storage, the reason written for it."""
    order = _order(db, order_id, current_user)
    order_follow_up.discard_leftovers(db, order, payload.embryo_ids, current_user, date.today())
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)


@router.post("/{order_id}/leftover/told", response_model=OrderDetail)
def client_told(order_id: int, payload: ClientTold, version: int | None = EXPECTED_VERSION,
                db: Session = Depends(get_db), current_user: User = Depends(ADMIN_ONLY)):
    """An administrator told the client that the embryos left over without storage are discarded: how, and the words
    sent, are kept (DEC-187)."""
    order = _order(db, order_id, current_user)
    check_version(db, order, version)
    order_follow_up.tell(db, order, current_user, date.today(), payload.way, payload.text)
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
    order_deliveries.refuse_unlinking(db, current_user.organization_id, transfer_id=transfer_id,
                                      what=f"ET {transfer.et_number}" if transfer.et_number is not None
                                      else f"Transfer record {transfer_id}")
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
    order_deliveries.refuse_unlinking(db, current_user.organization_id, cycle_id=cycle_id,
                                      what=f"Insemination {cycle.code or cycle_id}")
    cycle.order_line_id = None
    db.commit()
    db.refresh(order)
    return _detail(db, order, current_user)
