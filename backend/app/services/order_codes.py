"""A new order's code, CO-<year>-<nn> (owner, 10 December 2026; migration 061, DEC-172).

The convention the programme already wrote by hand (CO-2026-01, CO-2026-02 ...) is now the server's: a new order saved
with no code is given the next number of its organization in the year of its order date (today's year when it has
none), on every flush, whatever the write path. The numbers count on from the highest CO-<year>-n already there, so the
orders typed before keep theirs; an imported order keeps the dataset's id (ORD-...). The organization's row is locked
while the number is chosen, as for a client's code (app/services/client_codes.py); the unique code is the last guard.
"""
from __future__ import annotations

import re
from datetime import date

from sqlalchemy import event
from sqlalchemy.orm import Session as SASession

from app.models.client_order import ClientOrder

PREFIX = "CO-"
NUMBERED = re.compile(r"^CO-(\d{4})-(\d+)$")


def number_of(code: str | None, year: int) -> int | None:
    found = NUMBERED.match((code or "").strip())
    return int(found.group(2)) if found and int(found.group(1)) == year else None


def code_for(year: int, number: int) -> str:
    return f"{PREFIX}{year}-{number:02d}"


def next_number(session, organization_id: int, year: int) -> int:
    from app.models.organization import Organization

    with session.no_autoflush:
        session.query(Organization.organization_id).filter(
            Organization.organization_id == organization_id).with_for_update().first()
        codes = session.query(ClientOrder.code).filter(ClientOrder.organization_id == organization_id,
                                                       ClientOrder.code.like(f"{PREFIX}{year}-%")).all()
    numbers = [n for (code,) in codes if (n := number_of(code, year)) is not None]
    return max(numbers, default=0) + 1


@event.listens_for(SASession, "before_flush")
def _give_codes(session, _flush_context, _instances):
    given: dict[tuple[int, int], int] = {}
    for order in list(session.new):
        if not isinstance(order, ClientOrder) or order.organization_id is None or (order.code or "").strip():
            continue
        year = (order.order_date or date.today()).year
        key = (order.organization_id, year)
        given[key] = given[key] + 1 if key in given else next_number(session, order.organization_id, year)
        order.code = code_for(year, given[key])
