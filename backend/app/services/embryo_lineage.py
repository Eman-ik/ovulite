"""An embryo's lineage (SRS FR3.4, BR3.4; demo critical path step 16, DEC-107).

An embryo linked to an IVF batch takes its donor, sire and OPU date from the batch and, through it, its OPU session.
A value given for one of them that disagrees with the lineage is refused (422). An embryo from a pooled session has
**mixed lineage**: no single donor, so a donor given for it is refused too (migration 021, DEC-94).

Applied when an embryo is created with a batch (POST /embryos/, and the batch's own entry form), and when an update
sets the batch or one of these fields. Records already stored are not re-checked on reading (REL-10).
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession

LINEAGE_FIELDS = ("donor_id", "sire_id", "opu_date")


def lineage_of(db: Session, batch: IVFBatch) -> dict:
    """What an embryo of this batch inherits: its OPU session, its donor (None for a pooled session), its sire and
    the session's date."""
    session = db.get(OPUSession, batch.opu_id)
    pooled = bool(session is not None and session.pooled)
    return {
        "opu_id": batch.opu_id,
        "donor_id": None if (session is None or pooled) else session.donor_id,
        "pooled": pooled,
        "sire_id": batch.sire_id,
        "opu_date": session.opu_date if session is not None else None,
    }


def _in_organization(db: Session, field: str, value, organization_id: int) -> bool:
    from app.models.donor import Donor
    from app.models.sire import Sire

    model = {"donor_id": Donor, "sire_id": Sire}.get(field)
    if model is None:
        return True
    row = db.get(model, value)
    return row is not None and row.organization_id == organization_id


def _shown(field: str, value) -> str:
    return value.isoformat() if isinstance(value, date) else f"#{value}"


def check(db: Session, values: dict, *, fill: bool) -> None:
    """Refuse a donor, sire or OPU date that disagrees with the embryo's batch (BR3.4); with ``fill``, set the ones
    not given from it."""
    ivf_batch_id: Optional[int] = values.get("ivf_batch_id")
    if ivf_batch_id is None:
        return
    batch = db.get(IVFBatch, ivf_batch_id)
    if batch is None:  # the caller's link check has already refused a missing or foreign batch
        return
    lineage = lineage_of(db, batch)
    if (lineage["pooled"] and values.get("donor_id") is not None
            and _in_organization(db, "donor_id", values["donor_id"], batch.organization_id)):
        raise HTTPException(422, f"IVF batch #{ivf_batch_id} comes from a pooled OPU session: its embryos have mixed "
                                 "lineage and no single donor (BR3.4).")
    for field, label in (("donor_id", "donor"), ("sire_id", "sire"), ("opu_date", "OPU date")):
        given, inherited = values.get(field), lineage[field]
        if given is not None and inherited is not None and given != inherited:
            if not _in_organization(db, field, given, batch.organization_id):
                continue  # another organization's record: the tenancy rule refuses it, in its own words
            raise HTTPException(422, f"The {label} does not agree with IVF batch #{ivf_batch_id}, whose {label} is "
                                     f"{_shown(field, inherited)} (BR3.4).")
        if fill and given is None and inherited is not None:
            values[field] = inherited


ORIGINS = ("IVF", "MOET", "Brought in")


def origin_for(ivf_batch_id, origin):
    """SRS FR3.5, BR3.5 (Phase 4d): an embryo made here comes from its IVF batch (stages are not skipped); one from
    elsewhere says so (MOET, or Brought in). Returns the origin to store, or refuses (422)."""
    if ivf_batch_id is not None:
        if origin not in (None, "IVF"):
            raise HTTPException(422, f"An embryo from an IVF batch was made here (IVF); {origin} is for an embryo "
                                     "with no IVF batch.")
        return "IVF"
    if origin in ("MOET", "Brought in"):
        return origin
    raise HTTPException(422, "An embryo made here needs its IVF batch: stages are not skipped (SRS BR3.5). An embryo "
                             "from elsewhere gives its origin, MOET or Brought in.")
