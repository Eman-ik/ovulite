"""SRS FR4.10, FR4.27, FR4.33 (Phase 1 step 22, migration 039): natural heat, and inseminations on the same templates.

* A protocol is a Synchronization template (steps by day offset) or Natural heat, which has no hormone steps (FR4.10):
  a step is refused on it, and a protocol with steps cannot become Natural heat.
* A transfer on a natural-heat protocol records the observed estrus date (FR4.27); heat was observed by definition.
  The estrus date and the heat day say the same thing (days from estrus to transfer): a blank heat day is filled from
  the date, and one that disagrees is refused. Imported transfers keep what the register wrote: the rule is checked
  when a transfer is created, or when an edit changes its protocol, estrus date or transfer date. Natural heat is its
  own protocol, so every comparison by protocol shows it as its own group.
* An insemination cycle may follow a protocol template from its start date (FR4.33): its steps are scheduled like a
  synchronization's, a treatment records the step it carries out, and the steps still to give appear on the
  veterinarian's worklist until the cycle's decision is recorded.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.protocol import Protocol
from app.models.protocol_step import ProtocolStep

NATURAL_HEAT = "Natural heat"
OPEN_DECISION = "Not recorded"  # an insemination cycle still running its protocol


def _refuse(message: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> None:
    raise HTTPException(code, message)


def is_natural_heat(protocol: Optional[Protocol]) -> bool:
    return protocol is not None and protocol.protocol_type == NATURAL_HEAT


def check_step_allowed(protocol: Protocol) -> None:
    """FR4.10: natural heat is a protocol with no hormone steps."""
    if is_natural_heat(protocol):
        _refuse(f"Protocol '{protocol.name}' is natural heat, which has no hormone steps (SRS FR4.10).")


def check_type_change(db: Session, protocol: Protocol, new_type: str) -> None:
    if new_type == NATURAL_HEAT and db.query(ProtocolStep).filter(ProtocolStep.protocol_id == protocol.protocol_id).count():
        _refuse(f"Protocol '{protocol.name}' has steps, so it cannot be natural heat; natural heat has no hormone steps "
                "(SRS FR4.10).")


def transfer_heat(db: Session, protocol_id: Optional[int], et_date: Optional[date], estrus_date: Optional[date],
                  heat_day: Optional[int], heat_observed: Optional[bool], natural_heat_rule: bool = True) -> dict:
    """FR4.27 on a transfer as it will stand; returns the values to fill in (the heat day, heat observed).

    `natural_heat_rule` is false for an edit that leaves the protocol, the estrus date and the transfer date alone, so
    an imported natural-heat transfer stays editable without a date the register never wrote."""
    fills: dict = {}
    natural = natural_heat_rule and is_natural_heat(db.get(Protocol, protocol_id) if protocol_id is not None else None)
    if natural:
        if estrus_date is None:
            _refuse("A transfer on natural heat records the observed estrus date (SRS FR4.27).")
        if heat_observed is False:
            _refuse("A transfer on natural heat cannot say heat was not observed (SRS FR4.27).")
        if heat_observed is None:
            fills["heat_observed"] = True
    if estrus_date is not None and et_date is not None:
        days = (et_date - estrus_date).days
        if heat_day is None:
            fills["heat_day"] = days
        elif heat_day != days:
            _refuse(f"The heat day says {heat_day}, but the observed estrus date is {days} days before the transfer: "
                    "one of them is wrong (SRS FR4.27).")
    return fills


def insemination_schedule(cycle, steps: list[ProtocolStep], today: date) -> list[dict]:
    """FR4.33: a cycle's template steps from its protocol start date, each Done (a treatment records it), Overdue,
    Due today or Upcoming while the cycle runs, and Not recorded once its decision is taken without it."""
    if cycle.protocol_id is None or cycle.protocol_start_date is None:
        return []
    done = {t.protocol_step_id: t.treatment_date for t in cycle.treatments if t.protocol_step_id is not None}
    running = cycle.decision == OPEN_DECISION
    out = []
    for step in sorted(steps, key=lambda s: (s.day_offset, s.step_name)):
        due = cycle.protocol_start_date + timedelta(days=step.day_offset)
        if step.step_id in done:
            state = "Done"
        elif not running:
            state = "Not recorded"
        elif due < today:
            state = "Overdue"
        elif due == today:
            state = "Due today"
        else:
            state = "Upcoming"
        out.append({"step_id": step.step_id, "step_name": step.step_name, "day_offset": step.day_offset,
                    "due_date": due, "days_from_today": (due - today).days, "state": state,
                    "done_on": done.get(step.step_id),
                    "treatment": " · ".join(p for p in (step.drug_name, step.dosage, step.route) if p) or None})
    return out
