"""The farms register (SRS FR2.33, FR2.12; Phase 4b, migration 046, DEC-131).

A farm is a site that keeps animals (`laboratories.is_farm`). Donors, recipients, transfers, OPU sessions and
insemination cycles reference one (`farm_id`). The rule is kept here, on every flush, for every write path (screens,
the API, the screen import, the offline importer and scripts), as the tenancy guard is:

* `farm_id` given: it must name a farm of the record's organization (422 otherwise); the written farm becomes its name.
* only the written farm given: it is matched to the register whatever its letter case or the spaces around it. A
  name the register does not have becomes a farm of its own (type Farm, no client known), listed as such on the
  sites page; nothing is merged with another farm, and a site of another type the records name as a farm keeps
  animals from then on (DayZee Farms is the laboratory and DayZee's own farm). A blank farm is no farm.
* an insemination cycle with no farm takes its recipient's.
* a site of type Farm always keeps animals.
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import event, func, inspect
from sqlalchemy.orm import Session as SASession

from app.models.laboratory import Laboratory

WRITTEN = "farm_location"


def key(name: str) -> str:
    return name.strip().lower()


def find(session, organization_id: int, name: str) -> Laboratory | None:
    with session.no_autoflush:
        return (session.query(Laboratory)
                .filter(Laboratory.organization_id == organization_id,
                        func.lower(func.trim(Laboratory.name)) == key(name)).first())


def _changed(state, attr: str, is_new: bool) -> bool:
    if attr not in state.attrs:
        return False
    return is_new or state.attrs[attr].history.has_changes()


@event.listens_for(SASession, "before_flush")
def _keep_farms(session, _flush_context, _instances):
    made: dict[tuple[int, str], Laboratory] = {}
    for instance in list(session.new) + list(session.dirty):
        if isinstance(instance, Laboratory):
            if instance.site_type == "Farm" and not instance.is_farm:
                instance.is_farm = True
            continue
        if not hasattr(instance, "farm_id") or getattr(instance, "organization_id", None) is None:
            continue
        state = inspect(instance)
        is_new = instance in session.new
        organization_id = instance.organization_id
        has_text = WRITTEN in state.mapper.column_attrs
        if _changed(state, "farm_id", is_new) and instance.farm_id is not None:
            with session.no_autoflush:
                farm = session.get(Laboratory, instance.farm_id)
            if farm is None or farm.organization_id != organization_id:
                continue  # the tenancy guard refuses it, with its own message
            if not farm.is_farm:
                raise HTTPException(status_code=422, detail=f"farm_id names '{farm.name}', a site that keeps no "
                                                            "animals; choose a farm (SRS FR2.33).")
            if has_text:
                instance.farm_location = farm.name
        elif has_text and _changed(state, WRITTEN, is_new):
            written = (instance.farm_location or "").strip()
            if not written:
                instance.farm_location = None
                instance.farm = None
                continue
            farm = made.get((organization_id, key(written))) or find(session, organization_id, written)
            if farm is None:
                farm = Laboratory(organization_id=organization_id, name=written, site_type="Farm", is_farm=True,
                                  notes="Added to the farms register from a record that named it (SRS FR2.33).")
                session.add(farm)
            elif not farm.is_farm:
                farm.is_farm = True
            made[(organization_id, key(written))] = farm
            instance.farm = farm
            instance.farm_location = farm.name
        elif is_new and instance.farm_id is None and type(instance).__name__ == "InseminationCycle":
            recipient_id = getattr(instance, "recipient_id", None)
            if recipient_id is not None:
                from app.models.recipient import Recipient
                with session.no_autoflush:
                    cow = session.get(Recipient, recipient_id)
                if cow is not None and cow.organization_id == organization_id:
                    instance.farm_id = cow.farm_id
