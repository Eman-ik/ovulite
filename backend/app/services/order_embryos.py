"""The embryos of an order, one row each, for the order's page (27 December 2026, DEC-204).

An embryo is the order's when it carries one of the order's lines (``embryos.order_line_id``: from its IVF batch, or
taken from the client's bank for a shortfall, DEC-201). Each row says where the embryo is now, from its own record:
its code (never its id, DEC-188), status, stage and grade, the day it was made (its IVF batch's), its freezing and
thaw, its place while frozen, why it was discarded, and the transfer it went to. Nothing is stored here; the order's
answer reads it on every request, for the staff who read the order. A voided embryo or transfer is left out, as every
read leaves them out.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session, joinedload

from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.embryo_bank import EmbryoThaw
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.services.transfer_labels import et_label


def _local_day(at: Optional[datetime]) -> Optional[date]:
    """The server's own day of a stored time; a time with no zone is UTC, as the app writes it."""
    if at is None:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).astimezone().date()


def of_order(db: Session, order: ClientOrder, org: int) -> list[dict]:
    lines = db.query(ClientOrderLine.line_id).filter(ClientOrderLine.order_id == order.order_id,
                                                     ClientOrderLine.organization_id == org)
    line_ids = [i for (i,) in lines]
    if not line_ids:
        return []
    embryos = (db.query(Embryo).options(joinedload(Embryo.storage_location))
               .filter(Embryo.organization_id == org, Embryo.order_line_id.in_(line_ids))
               .order_by(Embryo.embryo_id).all())
    if not embryos:
        return []
    ids = [e.embryo_id for e in embryos]
    batch_ids = {e.ivf_batch_id for e in embryos} - {None}
    made = dict(db.query(IVFBatch.ivf_batch_id, IVFBatch.ivf_date)
                .filter(IVFBatch.organization_id == org, IVFBatch.ivf_batch_id.in_(batch_ids))) if batch_ids else {}
    thaws = {t.embryo_id: t for t in db.query(EmbryoThaw).filter(EmbryoThaw.organization_id == org,
                                                                 EmbryoThaw.embryo_id.in_(ids))}
    transfers: dict[int, ETTransfer] = {}
    for t in (db.query(ETTransfer).filter(ETTransfer.organization_id == org, ETTransfer.embryo_id.in_(ids))
              .order_by(ETTransfer.et_date, ETTransfer.transfer_id)):
        transfers[t.embryo_id] = t  # the latest, should an embryo ever carry two
    rows = []
    for e in embryos:
        thaw: Optional[EmbryoThaw] = thaws.get(e.embryo_id)
        t: Optional[ETTransfer] = transfers.get(e.embryo_id)
        rows.append({
            "embryo_id": e.embryo_id, "code": e.code, "order_line_id": e.order_line_id, "status": e.status,
            "stage": e.stage, "grade": e.grade, "made_on": made.get(e.ivf_batch_id),
            "freezing_date": e.freezing_date,
            "thawed_on": _local_day(thaw.thawed_at) if thaw else None,
            "thaw_survived": thaw.survived if thaw else None,
            "location": e.storage_location.label if e.storage_location and e.status == "Frozen" else None,
            "discarded_reason": e.discarded_reason if e.status == "Discarded" else None,
            "released_on": e.released_on,
            "transfer_id": t.transfer_id if t else None, "transfer_label": et_label(t) if t else None,
            "transferred_on": t.et_date if t else None,
        })
    return rows
