"""A client follows their order on the public page with its tracking ID (owner, 13 December 2026; DEC-191).

The ID, TRK-XXXX-XXXX-XXXX, is drawn at random from 31 letters and digits that cannot be misread (about 59 bits), given
to every new order on every flush and to every order already recorded by migration 072; an administrator may replace it,
and the old one then finds nothing. Whoever holds the ID sees the order's progress, so the answer holds only what a
client may be told: the order's number and status, its stages with their days, and its pregnancies as counts. Never a
name, a tag, an ET number, an embryo's code, a laboratory count, who did a step, the terms or a note.

The stages are where each line stands (``order_stepper.steps()``, DEC-189), worked out from the records on every request:
nothing is stored and nobody updates it. Lines of one service make one timeline; a stage is done when every line has
done it (its day the latest), under way when some have, and its count says how many. A step the records ended with
nothing to go on says so in fixed words. A Closed or Cancelled order still answers, with its status and the day it
ended (the owner's option A).

While the order has fewer pregnancies confirmed than ordered, the second check and the handover stay under way and carry
``progress``, "1 of 10" (DEC-204): one pregnancy handed over does not finish a ten-pregnancy order. An order not started
(New) with no record shows nothing under way after the order itself.
"""
from __future__ import annotations

import re
import secrets
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import event
from sqlalchemy.orm import Session
from sqlalchemy.orm import Session as SASession

from app.models.audit_event import RECORD_UPDATED, AuditEvent
from app.models.client_order import ClientOrder

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # no 0, O, 1, I or L (migration 072 keeps a copy)
PREFIX = "TRK-"
_BODY = re.compile(rf"^[{ALPHABET}]{{12}}$")

# What the client reads for each step (DEC-189's keys), and for a step the records ended.
LABEL = {"order": "Order placed", "opu": "Eggs collected (OPU)", "ivf": "Fertilisation (IVF)",
         "embryos": "Embryos ready", "transfer": "Embryo transfer", "insemination": "Insemination",
         "first_check": "First pregnancy check", "second_check": "Pregnancy confirmed (second check)",
         "handover": "Handed over to you"}
ENDED = {"ivf": "No usable eggs were collected", "embryos": "No embryo developed",
         "second_check": "No pregnancy to confirm", "handover": "Nothing to hand over"}
STATUS = {"New": "Received", "In progress": "In progress", "Completed": "Completed", "Closed": "Closed",
          "Cancelled": "Cancelled"}
ENDED_ORDER = ("Closed", "Cancelled")


def new_code() -> str:
    body = "".join(secrets.choice(ALPHABET) for _ in range(12))
    return f"{PREFIX}{body[:4]}-{body[4:8]}-{body[8:]}"


def normalise(text: str) -> Optional[str]:
    """The ID as written by a person (any case, spaces, dashes, with or without TRK), or None if it cannot be one."""
    body = re.sub(r"[^0-9A-Z]", "", (text or "").upper())
    if body.startswith("TRK"):
        body = body[3:]
    if not _BODY.match(body):
        return None
    return f"{PREFIX}{body[:4]}-{body[4:8]}-{body[8:]}"


def replace(order: ClientOrder) -> str:
    """A new ID for the order; the old one finds nothing from now on (an administrator's, audited as an edit)."""
    order.tracking_code = new_code()
    return order.tracking_code


@event.listens_for(SASession, "before_flush")
def _give_codes(session, _flush_context, _instances):
    for order in list(session.new):
        if isinstance(order, ClientOrder) and not order.tracking_code:
            order.tracking_code = new_code()


def find(db: Session, text: str) -> Optional[ClientOrder]:
    code = normalise(text)
    if code is None:
        return None
    return db.query(ClientOrder).filter(ClientOrder.tracking_code == code).first()


def _local_day(at: Optional[datetime]) -> Optional[date]:
    """The server's own day of a stored time: a time with no zone is UTC, as the app writes it (``server_clock``)."""
    if at is None:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).astimezone().date()


def _ended_on(db: Session, order: ClientOrder) -> Optional[date]:
    """The day a Closed or Cancelled order took that status, from the audit trail (else its last change)."""
    if order.status not in ENDED_ORDER:
        return None
    rows = (db.query(AuditEvent.occurred_at, AuditEvent.detail)
            .filter(AuditEvent.target_type == "client_order", AuditEvent.target_id == str(order.order_id),
                    AuditEvent.event_type == RECORD_UPDATED, AuditEvent.organization_id == order.organization_id)
            .order_by(AuditEvent.audit_id.desc()))
    for occurred_at, detail in rows:
        after = (detail or {}).get("after") or {}
        if after.get("status") == order.status:
            return _local_day(occurred_at)
    return _local_day(order.updated_at)


def _combined(key: str, found: list[dict], progress: Optional[str] = None) -> dict:
    """One stage of a service's timeline from the same step of each of its lines."""
    done = [s for s in found if s["state"] == "done"]
    ended = [s for s in found if s["state"] == "ended"]
    finished = len(done) + len(ended)
    days = [s["on"] for s in done if s["on"]]
    if finished == len(found):
        state = "done" if done else "ended"
    elif finished or any(s["state"] == "now" for s in found):
        state = "now"
    else:
        state = "waiting"
    return {"key": key, "label": LABEL.get(key, key), "state": state,
            "completed_on": max(days) if state == "done" and days else None,
            "note": ENDED.get(key) if state == "ended" else None,
            "lines_done": finished, "lines": len(found), "progress": progress}


def for_client(db: Session, order: ClientOrder) -> dict:
    """What the public page shows for the order: nothing a client may not be told (see the module's note)."""
    # Imported here: app.database loads this module for its listener, before the routers' dependencies exist.
    from app.services import order_progress, order_stepper
    org = order.organization_id
    lines = {line.line_id: line for line in order.lines}
    services: dict[str, list[list[dict]]] = {}
    for line in order_stepper.steps(db, order, org):
        purpose = lines[line["line_id"]].purpose if line["line_id"] in lines else None
        service = "Insemination" if purpose == "Insemination" else "Embryo transfer"
        services.setdefault(service, []).append(line["steps"])
    p = order_progress.progress(db, order, org)
    # The order's own counts beside the stages they finish (one service only: the counts are the order's).
    counts = {}
    if len(services) == 1 and p.get("ordered") is not None and p.get("delivered") is not None:
        counts = {"second_check": f"{p['delivered']} of {p['ordered']}",
                  "handover": f"{p.get('handed_over') or 0} of {p['ordered']}"}
    tracks = []
    for service, per_line in services.items():
        keys = [s["key"] for s in per_line[0]]
        stages = [_combined(key, [next(s for s in steps if s["key"] == key) for steps in per_line], counts.get(key))
                  for key in keys]
        finished = [i for i, s in enumerate(stages) if s["state"] in ("done", "ended")]
        if order.status == "New" and finished == [0]:
            # Not started and nothing recorded: no step is under way yet (the review's item 20).
            for stage in stages[1:]:
                stage["state"] = "waiting"
        elif finished and finished[-1] + 1 < len(stages) and stages[finished[-1] + 1]["state"] == "waiting":
            # The step after the last one finished is under way, even when an earlier one has no record on this
            # order (an embryo from the bank has no OPU of its own): the client sees where the order is now.
            stages[finished[-1] + 1]["state"] = "now"
        tracks.append({"service": service, "lines": len(per_line), "stages": stages})

    ended_on = _ended_on(db, order)
    days = [s["completed_on"] for t in tracks for s in t["stages"] if s["completed_on"]]
    days += [d["delivered_on"] for d in p.get("deliveries", []) if d.get("delivered_on")]
    if ended_on:
        days.append(ended_on)
    if order.order_date:
        days.append(order.order_date)
    return {
        "order_code": order.code,
        "status": STATUS.get(order.status, order.status),
        "ended_on": ended_on,
        "order_date": order.order_date,
        "tracks": tracks,
        "pregnancies": {"ordered": p.get("ordered"), "confirmed": p.get("delivered"),
                        "pregnant_at_first_check": p.get("pregnant_at_first_check"),
                        "confirmed_at": order_progress.definition_text(order) if order.delivered_basis else None},
        "last_updated": max(days) if days else None,
    }
