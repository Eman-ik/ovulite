"""SRS FR10.15 (Phase 1 step 23, migration 040): a client's full history keeps every report produced or sent.

`keep()` stores each client report as produced, its bytes and their SHA-256, so the copy a client received can be
produced again exactly (`copy()` answers the stored bytes, never a rebuild); `history()` lists a client's orders, the
records linked to it and its reports; `mark_sent()` records when a report was sent, to whom and by whom (once).
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.client_order import ClientOrder
from app.models.client_report import ClientReport
from app.models.user import User
from app.version import VERSION


def keep(db: Session, report: dict, fmt: str, content: bytes, media_type: str, filename: str, user: User) -> ClientReport:
    """Store the report as produced; the caller commits."""
    client_id = report["client_id"]
    last = (db.query(func.max(ClientReport.number)).filter(ClientReport.client_id == client_id).scalar()) or 0
    kept = ClientReport(organization_id=user.organization_id, client_id=client_id, order_id=report.get("order_id"),
                        number=last + 1, format=fmt, filename=filename, media_type=media_type, content=content,
                        sha256=hashlib.sha256(content).hexdigest(), size_bytes=len(content), scope=report["scope"],
                        release=VERSION, produced_by_user_id=user.user_id)
    db.add(kept)
    db.flush()
    return kept


def _owned(db: Session, report_id: int, user: User) -> ClientReport:
    found = db.query(ClientReport).filter(ClientReport.report_id == report_id,
                                          ClientReport.organization_id == user.organization_id).first()
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found in your organization")
    return found


def copy(db: Session, report_id: int, user: User) -> ClientReport:
    """The kept report, exactly as it was produced."""
    return _owned(db, report_id, user)


def mark_sent(db: Session, report_id: int, sent_to: str, user: User) -> ClientReport:
    kept = _owned(db, report_id, user)
    if kept.sent_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Report {kept.number} was already recorded as sent on "
                            f"{kept.sent_at.strftime('%Y-%m-%d %H:%M')} UTC to {kept.sent_to}. Produce a new one to "
                            "send again.")
    kept.sent_at = datetime.now(timezone.utc).replace(tzinfo=None)
    kept.sent_to = sent_to.strip()
    kept.sent_by_user_id = user.user_id
    return kept


def _usernames(db: Session, ids: set) -> dict:
    ids = {i for i in ids if i}
    return dict(db.query(User.user_id, User.username).filter(User.user_id.in_(ids)).all()) if ids else {}


def describe(db: Session, kept: list[ClientReport]) -> list[dict]:
    names = _usernames(db, {k.produced_by_user_id for k in kept} | {k.sent_by_user_id for k in kept})
    orders = {o.order_id: o.code or f"Order {o.order_id}"
              for o in db.query(ClientOrder).filter(ClientOrder.order_id.in_({k.order_id for k in kept if k.order_id}))}
    return [{"report_id": k.report_id, "number": k.number, "format": k.format, "filename": k.filename,
             "scope": k.scope, "order_id": k.order_id, "order": orders.get(k.order_id), "release": k.release,
             "sha256": k.sha256, "size_bytes": k.size_bytes, "produced_at": k.produced_at,
             "produced_by": names.get(k.produced_by_user_id), "sent_at": k.sent_at, "sent_to": k.sent_to,
             "sent_by": names.get(k.sent_by_user_id),
             "corrected_after_sending": corrected_after_sending(db, k)} for k in kept]


def _scope_transfers(db: Session, k: ClientReport):
    """The transfers a kept report covers: its client's, or its order's lines'."""
    from app.models.client_order import ClientOrderLine
    from app.models.et_transfer import ETTransfer

    q = db.query(ETTransfer.transfer_id, ETTransfer.et_number).filter(ETTransfer.organization_id == k.organization_id)
    if k.order_id:
        lines = db.query(ClientOrderLine.line_id).filter(ClientOrderLine.order_id == k.order_id)
        return dict(q.filter(ETTransfer.order_line_id.in_(lines)).all())
    return dict(q.filter(ETTransfer.client_id == k.client_id).all())


def corrected_after_sending(db: Session, k: ClientReport) -> list[dict]:
    """SRS FR10.16: each correction to a record the report covers (its transfers, their checks and calvings) made
    after the report was sent, so the client can be told. Empty while the report is not sent."""
    from app.models.record_correction import RecordCorrection

    if k.sent_at is None:
        return []
    scope = _scope_transfers(db, k)
    if not scope:
        return []
    # sent_at is kept as UTC without a zone and corrected_at with one: compared here, both in UTC, so the database's
    # session time zone cannot shift one against the other.

    def utc(moment):
        return moment.astimezone(timezone.utc).replace(tzinfo=None) if moment.tzinfo else moment

    rows = [c for c in (db.query(RecordCorrection).filter(RecordCorrection.organization_id == k.organization_id,
                                                          RecordCorrection.transfer_id.in_(list(scope)))
                        .order_by(RecordCorrection.corrected_at).all())
            if utc(c.corrected_at) > utc(k.sent_at)]
    names = _usernames(db, {c.corrected_by_user_id for c in rows})
    return [{"correction_id": c.correction_id, "et_number": scope.get(c.transfer_id), "record_type": c.record_type,
             "field": c.field, "old_value": c.old_value, "new_value": c.new_value, "reason": c.reason,
             "corrected_at": c.corrected_at, "corrected_by": names.get(c.corrected_by_user_id)} for c in rows]


def sent_summary(db: Session, user: User) -> dict:
    """FR10.16 and the success measure of ID §7: client reports sent, and how many were corrected afterwards."""
    sent = (db.query(ClientReport).filter(ClientReport.organization_id == user.organization_id,
                                          ClientReport.sent_at.isnot(None)).all())
    corrected = [k for k in sent if corrected_after_sending(db, k)]
    return {"sent": len(sent), "corrected_after_sending": len(corrected),
            "reports": describe(db, corrected)}


def reports_of(db: Session, client_id: int, user: User) -> list[dict]:
    kept = (db.query(ClientReport).filter(ClientReport.client_id == client_id,
                                          ClientReport.organization_id == user.organization_id)
            .order_by(ClientReport.number.desc()).all())
    return describe(db, kept)


def history(db: Session, client_id: int, user: User, report: Optional[dict]) -> dict:
    """The client's orders, the records linked to it (from the report's own build) and every report kept."""
    orders = (db.query(ClientOrder).filter(ClientOrder.client_id == client_id,
                                           ClientOrder.organization_id == user.organization_id)
              .order_by(ClientOrder.order_id).all())
    return {
        "client_id": client_id,
        "client": report["client"] if report else None,
        "orders": [{"order_id": o.order_id, "code": o.code or f"Order {o.order_id}"} for o in orders],
        "transfers": report["transfers"] if report else 0,
        "inseminations": report["inseminations"] if report else 0,
        "embryos_in_storage": len(report["embryos"]) if report else 0,
        "reports": (kept := reports_of(db, client_id, user)),
        "reports_corrected_after_sending": sum(1 for r in kept if r["corrected_after_sending"]),
    }
