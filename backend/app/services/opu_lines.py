"""The order lines an OPU session serves (the end-to-end review's #16, DEC-206; migration 073).

A session serves its own line (``opu_sessions.order_line_id``) and, when it is pooled, the line each donor was collected
for (``opu_session_donors.order_line_id``): two clients' cows collected together serve both orders. Every rule that asks
"has this order's OPU been done?" reads it through ``serving()``, never the session's own line alone.
"""
from __future__ import annotations

from sqlalchemy import or_

from app.models.opu_session import OPUSession
from app.models.opu_session_donor import OPUSessionDonor


def serving(line_ids):
    """The filter for the OPU sessions that serve any of these lines."""
    line_ids = list(line_ids)
    return or_(OPUSession.order_line_id.in_(line_ids),
               OPUSession.donor_links.any(OPUSessionDonor.order_line_id.in_(line_ids)))


def lines_of(session: OPUSession) -> list[int]:
    """The lines a session serves, its own first."""
    out = [session.order_line_id] if session.order_line_id is not None else []
    for link in session.donor_links:
        if link.order_line_id is not None and link.order_line_id not in out:
            out.append(link.order_line_id)
    return out
