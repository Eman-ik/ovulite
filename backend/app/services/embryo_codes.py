"""An embryo's code, EM-<year>-<nnnn> (the review's item 12, the owner's choice of 12 December 2026; migration 070,
DEC-188).

People name an embryo by this code, never by its database number. A new embryo is given the next number of its
organization in the year of its OPU day (else its freezing day, else today), on every flush, whatever the write path;
voided embryos keep theirs and are counted, so a number is never given twice. The organization's row is locked while
the number is chosen, as for an order's code (app/services/order_codes.py); the unique index is the last guard.
"""
from __future__ import annotations

import re
from datetime import date

from sqlalchemy import event
from sqlalchemy.orm import Session as SASession

from app.models.embryo import Embryo

PREFIX = "EM-"
NUMBERED = re.compile(r"^EM-(\d{4})-(\d+)$")


def code_for(year: int, number: int) -> str:
    return f"{PREFIX}{year}-{number:04d}"


def label(embryo) -> str:
    """How an embryo is named in a message: its code, else its number (an embryo not saved yet has neither)."""
    code = getattr(embryo, "code", None)
    return code or f"#{embryo.embryo_id}"


def name_of(session, embryo_id) -> str:
    """How an embryo known only by its id is named in a message: its code, else its number."""
    code = session.query(Embryo.code).filter(Embryo.embryo_id == embryo_id).scalar() if embryo_id is not None else None
    return code or f"#{embryo_id}"


def next_number(session, organization_id: int, year: int) -> int:
    from app.models.organization import Organization

    with session.no_autoflush:
        session.query(Organization.organization_id).filter(
            Organization.organization_id == organization_id).with_for_update().first()
        codes = (session.query(Embryo.code).filter(Embryo.organization_id == organization_id,
                                                   Embryo.code.like(f"{PREFIX}{year}-%"))
                 .execution_options(include_voided=True).all())
    numbers = [int(m.group(2)) for (code,) in codes if (m := NUMBERED.match(code or "")) and int(m.group(1)) == year]
    return max(numbers, default=0) + 1


@event.listens_for(SASession, "before_flush")
def _give_codes(session, _flush_context, _instances):
    given: dict[tuple[int, int], int] = {}
    for embryo in list(session.new):
        if not isinstance(embryo, Embryo) or embryo.organization_id is None or embryo.code:
            continue
        year = (embryo.opu_date or embryo.freezing_date or date.today()).year
        key = (embryo.organization_id, year)
        given[key] = given[key] + 1 if key in given else next_number(session, embryo.organization_id, year)
        embryo.code = code_for(year, given[key])
