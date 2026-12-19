"""An order's end decides its embryos (owner, 12 December 2026; DEC-182, P1 phase 2).

An order is ended by an administrator: Cancelled (it stops, with its reason) or Closed (fewer pregnancies delivered than
ordered, accepted, with its reason). Either way its embryos still in the programme's hands (fresh, thawed, frozen or
reserved by a planned transfer) are decided one by one in the same request, so none is left ready for an order that is
over:

* **Keep**: a frozen embryo (never thawed) stays in the bank for the client, under the order's storage.
* **Discard**: the embryo is Discarded, the reason naming the order. A fresh or thawed embryo can only be discarded
  here; to keep a fresh one, freeze it first (its Freeze record), then end the order.

An order is completed only when none of its embryos is still in the laboratory, fresh or thawed (owner, 13 December
2026; DEC-192): each is transferred, frozen (on an order that stores embryos) or discarded first
(``in_laboratory()``). A frozen one stays in the bank under the order's storage.

An open planned transfer of such an embryo is cancelled with the order: a frozen embryo kept returns to stock, any
other is discarded (the planned transfer's own rules, ``field_rules.cancel_plan``). Worked out from the records; an
order with no such embryo is ended as before.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.planned_transfer import PlannedTransfer
from app.models.user import User
from app.services import embryo_bank
from app.services.field_rules import cancel_plan

ENDINGS = ("Cancelled", "Closed")
OPEN_STATUSES = ("In Culture", "Transferable", "Assigned", "Thawed", "Frozen")
FATES = ("Keep", "Discard")


def _keepable(db: Session, embryo: Embryo) -> bool:
    """A frozen embryo never thawed can stay in the bank."""
    return embryo_bank.is_frozen(embryo) and embryo.status != "Thawed" and embryo_bank.thaw_of(db, embryo) is None


def open_embryos(db: Session, order: ClientOrder, org: int) -> list[dict]:
    """The order's embryos still to decide when it ends, each with the fates it may take."""
    line_ids = [i for (i,) in db.query(ClientOrderLine.line_id).filter(ClientOrderLine.order_id == order.order_id,
                                                                       ClientOrderLine.organization_id == org)]
    if not line_ids:
        return []
    embryos = (db.query(Embryo).filter(Embryo.organization_id == org, Embryo.order_line_id.in_(line_ids),
                                       Embryo.status.in_(OPEN_STATUSES)).order_by(Embryo.embryo_id).all())
    planned = {e for (e,) in db.query(PlannedTransfer.embryo_id).filter(
        PlannedTransfer.organization_id == org, PlannedTransfer.status == "Planned",
        PlannedTransfer.embryo_id.in_([e.embryo_id for e in embryos] or [0]))}
    out = []
    for e in embryos:
        keep = _keepable(db, e)
        out.append({"embryo_id": e.embryo_id, "code": e.code, "status": e.status, "frozen": keep,
                    "planned": e.embryo_id in planned,
                    "straw_label": e.straw_label, "fates": list(FATES) if keep else ["Discard"]})
    return out


def in_laboratory(db: Session, order: ClientOrder, org: int) -> list[dict]:
    """DEC-192: the order's embryos still in the laboratory (fresh or thawed, reserved or not): none may be left when the
    order is completed."""
    return [r for r in open_embryos(db, order, org) if not r["frozen"]]


def refuse_completing(db: Session, order: ClientOrder, org: int) -> None:
    left = in_laboratory(db, order, org)
    if left:
        n = len(left)
        names = ", ".join(r["code"] or f"embryo {r['embryo_id']}" for r in left[:3]) + (" and more" if n > 3 else "")
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"The order cannot be completed: {n} of its embryo{'' if n == 1 else 's'} "
                            f"{'is' if n == 1 else 'are'} still in the laboratory ({names}). Transfer, freeze (if the "
                            "client asked for storage) or discard each first.")


def end(db: Session, order: ClientOrder, ending: str, reason: str, fates: Optional[list], user: User) -> int:
    """Decide each open embryo of the order as it ends; refused (409) until every one is decided, and only as it may.
    Returns how many embryos were discarded."""
    org = user.organization_id
    waiting = {r["embryo_id"]: r for r in open_embryos(db, order, org)}
    chosen = {f.embryo_id: f.fate for f in (fates or [])}
    stray = [i for i in chosen if i not in waiting]
    if stray:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Embryo #{stray[0]} is not one of this order's embryos to "
                                                      "decide: open the order again")
    undecided = [i for i in waiting if i not in chosen]
    if undecided:
        n = len(waiting)
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Decide each of the order's {n} embryo{'' if n == 1 else 's'} still in the programme before "
                            f"it is {ending.lower()}: keep a frozen one in the bank or discard it "
                            f"(embryo {waiting[undecided[0]]['code'] or f'#{undecided[0]}'} is not decided)")
    for embryo_id, fate in chosen.items():
        if fate not in waiting[embryo_id]["fates"]:
            raise HTTPException(422, f"Embryo {waiting[embryo_id]['code'] or f'#{embryo_id}'} is {waiting[embryo_id]['status']}: only a frozen embryo, "
                                     "never thawed, is kept in the bank. Freeze a fresh one first to keep it.")
    name = order.code or f"order {order.order_id}"
    why = f"Order {name} {ending.lower()}: {reason}"[:500]
    discarded = 0
    for embryo in db.query(Embryo).filter(Embryo.organization_id == org, Embryo.embryo_id.in_(list(chosen) or [0])):
        fate = chosen[embryo.embryo_id]
        keep = waiting[embryo.embryo_id]["frozen"]
        plan = (db.query(PlannedTransfer).filter(PlannedTransfer.organization_id == org,
                                                 PlannedTransfer.embryo_id == embryo.embryo_id,
                                                 PlannedTransfer.status == "Planned").first())
        if plan is not None:  # a frozen embryo returns to stock first; any other is discarded by the plan's own rule
            cancel_plan(db, user, plan, why, "Returned to stock" if keep else "Discarded")
        if fate == "Discard" and embryo.status != "Discarded":
            embryo_bank.check_status_change(embryo, "Discarded")
            embryo.status = "Discarded"
            embryo.discarded_reason = why
            embryo_bank.leave_bank_if_out(embryo)
        if fate == "Discard":
            embryo.discarded_reason = why
            discarded += 1
    return discarded
