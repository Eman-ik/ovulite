"""The embryos the grading page offers, with what each one's record says (owner, 9 December).

The embryologist chooses the embryo from a list, and its day, stage, grade and donor breed come from its record: they are
not typed, so the details kept with an image cannot disagree with the embryo they belong to. Only embryos the grader can
assess are offered (not discarded, a blastocyst stage or none recorded: ``grader_scope``), and only those still in the
laboratory's hands (in culture, transferable, frozen, thawed or assigned).
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from sqlalchemy import String, cast, or_
from sqlalchemy.orm import Session

from app.models.donor import Donor
from app.models.embryo import Embryo
from app.models.embryo_observation import EmbryoObservation
from app.models.ivf_batch import IVFBatch
from app.services.grader_scope import BLASTOCYST_STAGES

OFFERED = ("In Culture", "Transferable", "Frozen", "Thawed", "Assigned")
DAYS = range(6, 9)  # the grading form's days of culture (FR6.6)
LIMIT = 100


def _day(embryo: Embryo, ivf_date: Optional[date], look: Optional[EmbryoObservation],
         today: date) -> tuple[Optional[int], Optional[str]]:
    """The embryo's day of culture and where it comes from: its latest look, else the days from its IVF date to its
    freezing (frozen) or to today (still in culture); None when none of these gives a day from 6 to 8."""
    if look is not None and look.day_number in DAYS:
        return look.day_number, f"its look of {look.observation_date.isoformat()}"
    if ivf_date is None:
        return None, None
    if embryo.freezing_date is not None:
        days, basis = (embryo.freezing_date - ivf_date).days, "its IVF date to its freezing"
    elif embryo.status in ("In Culture", "Transferable"):
        days, basis = (today - ivf_date).days, "its IVF date to today"
    else:
        return None, None
    return (days, basis) if days in DAYS else (None, None)


def describe(db: Session, embryos: list[Embryo], today: Optional[date] = None) -> list[dict]:
    """Each embryo's details from its own records, in the order given."""
    today = today or date.today()
    if not embryos:
        return []
    ids = [e.embryo_id for e in embryos]
    batches = {b.ivf_batch_id: b.ivf_date for b in db.query(IVFBatch).filter(
        IVFBatch.ivf_batch_id.in_({e.ivf_batch_id for e in embryos if e.ivf_batch_id is not None}))}
    donors = {d.donor_id: d for d in db.query(Donor).filter(
        Donor.donor_id.in_({e.donor_id for e in embryos if e.donor_id is not None}))}
    looks: dict[int, EmbryoObservation] = {}
    for look in (db.query(EmbryoObservation).filter(EmbryoObservation.embryo_id.in_(ids))
                 .order_by(EmbryoObservation.observation_date, EmbryoObservation.observation_id)):
        looks[look.embryo_id] = look  # the latest wins
    out = []
    for e in embryos:
        day, basis = _day(e, batches.get(e.ivf_batch_id), looks.get(e.embryo_id), today)
        donor = donors.get(e.donor_id)
        out.append({"embryo_id": e.embryo_id, "status": e.status, "fresh_or_frozen": e.fresh_or_frozen, "stage": e.stage,
                    "grade": e.grade, "embryo_day": day, "day_basis": basis,
                    "donor_tag": donor.tag_id if donor else None, "donor_breed": donor.breed if donor else None,
                    "opu_date": e.opu_date.isoformat() if e.opu_date else None})
    return out


def choices(db: Session, organization_id: int, search: Optional[str] = None) -> list[dict]:
    """The newest embryos the grader can assess, at most ``LIMIT``, found by embryo code (DEC-188), ID or donor tag."""
    query = (db.query(Embryo).outerjoin(Donor, Donor.donor_id == Embryo.donor_id)
             .filter(Embryo.organization_id == organization_id, Embryo.status.in_(OFFERED),
                     or_(Embryo.stage.is_(None), Embryo.stage.in_(list(BLASTOCYST_STAGES)))))
    text = (search or "").strip()
    if text:
        query = query.filter(or_(cast(Embryo.embryo_id, String) == text, Embryo.code.ilike(f"%{text}%"),
                                 Donor.tag_id.ilike(f"%{text}%")))
    return describe(db, query.order_by(Embryo.embryo_id.desc()).limit(LIMIT).all())
