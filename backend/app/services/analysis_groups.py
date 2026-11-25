"""The counts behind the analytics pages (SRS FR7.5, FR7.22, FR7.24; DEC-146).

The Transfers, Pregnancy and Lab analyses used to read every transfer, OPU session and IVF batch into the browser and
count there, so opening an analysis page gave its reader every record behind it. The counts are made here instead: each
group with how many transfers have each recorded first-check result, the checks against each other, the lab's totals.
Nothing here names a client, a farm, a person or a single transfer.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from typing import Optional

from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.opu_session_donor import OPUSessionDonor

NOT_RECORDED = "Not recorded"


def _group(rows: list[ETTransfer], key) -> list[dict]:
    """Each group with its transfers counted by the first-check result as recorded ("" where none is)."""
    found: dict[str, Counter] = defaultdict(Counter)
    for t in rows:
        found[key(t) or NOT_RECORDED][(t.pc1_result or "").strip()] += 1
    return [{"key": k, "results": dict(c)} for k, c in sorted(found.items())]


def transfers(db: Session, org_id: int, date_from: Optional[date], date_to: Optional[date], farm: Optional[str]) -> dict:
    q = (db.query(ETTransfer).options(joinedload(ETTransfer.protocol), joinedload(ETTransfer.embryo).joinedload(Embryo.sire))
         .filter(ETTransfer.organization_id == org_id))
    if date_from:
        q = q.filter(ETTransfer.et_date >= date_from)
    if date_to:
        q = q.filter(ETTransfer.et_date <= date_to)
    if farm:
        q = q.filter(ETTransfer.farm_location == farm)
    rows = q.all()
    crossed: Counter = Counter(((t.pc1_result or "").strip(), t.pc2_result.strip()) for t in rows if t.pc2_result)
    return {
        "transfers": len(rows),
        "by_month": _group(rows, lambda t: t.et_date.strftime("%Y-%m") if t.et_date else None),
        "by_fresh_or_frozen": _group(rows, lambda t: t.embryo.fresh_or_frozen if t.embryo else None),
        "by_protocol": _group(rows, lambda t: t.protocol.name if t.protocol else None),
        "by_grade": _group(rows, lambda t: f"Grade {t.embryo.grade}" if t.embryo and t.embryo.grade is not None else None),
        "by_sire": _group(rows, lambda t: t.embryo.sire.name if t.embryo and t.embryo.sire else None),
        "second_checks": [{"first": a, "second": b, "transfers": n} for (a, b), n in sorted(crossed.items())],
    }


STAGES = ("oocytes_used", "mature_oocytes", "cleaved_embryos", "blastocysts")


def laboratory(db: Session, org_id: int, date_from: Optional[date], date_to: Optional[date]) -> dict:
    """OPU sessions, IVF batches and donors, counted. A donor's pooled session counts whole for each donor (DEC-94)."""
    sessions = [s for s in db.query(OPUSession).options(selectinload(OPUSession.donor_links).joinedload(OPUSessionDonor.donor))
                .filter(OPUSession.organization_id == org_id).all()
                if _within(s.opu_date, date_from, date_to)]
    batches = [b for b in db.query(IVFBatch).options(joinedload(IVFBatch.opu_session))
               .filter(IVFBatch.organization_id == org_id).all()
               if _within(b.ivf_date or (b.opu_session.opu_date if b.opu_session else None), date_from, date_to)]
    stages = []
    for field in STAGES:
        both = [b for b in batches if getattr(b, field) is not None and b.oocytes_used]
        stages.append({"key": field, "recorded_in": sum(1 for b in batches if getattr(b, field) is not None),
                       "total": sum(getattr(b, field) or 0 for b in batches),
                       "numerator": sum(getattr(b, field) for b in both), "denominator": sum(b.oocytes_used for b in both),
                       "rate_batches": len(both)})
    donors: dict[int, dict] = {}
    for s in sessions:
        for link in s.donor_links:
            d = donors.setdefault(link.donor_id, {"donor_id": link.donor_id, "tag": link.donor.tag_id if link.donor else f"#{link.donor_id}",
                                                  "sessions": 0, "pooled": 0, "with_count": 0, "oocytes": 0})
            d["sessions"] += 1
            d["pooled"] += 1 if s.pooled else 0
            if s.oocytes_recovered is not None:
                d["with_count"] += 1
                d["oocytes"] += s.oocytes_recovered
    return {"opu_sessions": len(sessions), "ivf_batches": len(batches), "stages": stages,
            "donors": sorted(donors.values(), key=lambda d: (-d["sessions"], d["tag"]))}


def _within(when: Optional[date], date_from: Optional[date], date_to: Optional[date]) -> bool:
    """As the pages' date filter (inDateRange): an undated record is in only when no range is chosen."""
    if when is None:
        return date_from is None and date_to is None
    return (date_from is None or when >= date_from) and (date_to is None or when <= date_to)
