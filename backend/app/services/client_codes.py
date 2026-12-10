"""Every client has a code, CL-1, CL-2 ... (owner, 9 and 10 December 2026; migration 060, DEC-171).

The code is the server's: no screen or request sets it. A client saved without one is given the next number of its
organization on every flush, whatever the write path (the client form, the order form's "+ New client", a lead made a
client, the importer). Migration 060 numbered the clients already there, the oldest first, and kept the code each had in
``source_code`` (the dataset's own id, which the importer finds a client by). Two clients saved at the same moment cannot
take one number: the organization's row is locked while the number is chosen (on PostgreSQL; the unique code is the last
guard), as a transfer's save does.
"""
from __future__ import annotations

import re

from sqlalchemy import event
from sqlalchemy.orm import Session as SASession

from app.models.client import Client

PREFIX = "CL-"
NUMBERED = re.compile(r"^CL-(\d+)$")


def number_of(code: str | None) -> int | None:
    found = NUMBERED.match((code or "").strip())
    return int(found.group(1)) if found else None


def next_number(session, organization_id: int) -> int:
    """The organization's next client number: one above the highest CL-n it holds."""
    from app.models.organization import Organization

    with session.no_autoflush:
        session.query(Organization.organization_id).filter(Organization.organization_id == organization_id).with_for_update().first()
        codes = session.query(Client.code).filter(Client.organization_id == organization_id, Client.code.like(PREFIX + "%")).all()
    numbers = [n for (code,) in codes if (n := number_of(code)) is not None]
    return max(numbers, default=0) + 1


def _number(session, clients) -> int:
    given: dict[int, int] = {}
    for client in clients:
        org = client.organization_id
        given[org] = given[org] + 1 if org in given else next_number(session, org)
        client.code = f"{PREFIX}{given[org]}"
    return len(clients)


@event.listens_for(SASession, "before_flush")
def _give_codes(session, _flush_context, _instances):
    _number(session, [c for c in list(session.new) + list(session.dirty)
                      if isinstance(c, Client) and c.organization_id is not None and not (c.code or "").strip()])


def fill_missing(db) -> int:
    """Clients saved with no code (none should be, since migration 060) are numbered; returns how many. The caller commits."""
    return _number(db, db.query(Client).filter((Client.code.is_(None)) | (Client.code == "")).order_by(Client.client_id).all())
