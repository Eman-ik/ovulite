"""Quality control of the laboratory (SRS FR8.1; Phase 6, DEC-136).

The laboratory's own rates, from its records (BR8.1: the database, never a file): OPU recovery (oocytes recovered per
follicle aspirated), maturation (mature oocytes out of those put to IVM), cleavage and blastocyst rates (of the
oocytes put to IVF), each overall and by operator, culture medium and month. A record counts only when both of its
numbers are recorded; a group with fewer than `MIN_GROUP_CASES` records is listed as too few cases and never judged
(FR8.13); a group is called higher or lower only when its whole 95% Wilson interval lies above or below the
laboratory's own rate. A measure no record allows says so, with how many records lack which number: it is never 0.
Pregnancy rates by technician, protocol and period stay with the transfers' quality control (`ml/qc`).
"""
from __future__ import annotations

from collections import defaultdict
from math import sqrt
from typing import Optional

from sqlalchemy.orm import Session

from app.models import IVFBatch, IVMBatch, OPUSession

NOT_RECORDED = "not recorded"


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def _measure(key: str, label: str, of: str, rows: list[tuple[Optional[int], Optional[int], dict]],
             groupings: dict[str, str], minimum: int) -> dict:
    """rows: (numerator, denominator, {grouping: value}) per record."""
    usable = [(k, n, by) for k, n, by in rows if k is not None and n and n > 0 and 0 <= k <= n]
    missing = len(rows) - len(usable)
    result = {"measure": key, "label": label, "of": of, "records": len(rows), "records_counted": len(usable),
              "records_missing_a_number": missing, "minimum": minimum, "rate": None, "interval": None,
              "groups": {}}
    if not usable:
        result["note"] = (f"No record holds both numbers yet ({missing} of {len(rows)} lack one), so this rate cannot "
                          "be computed." if rows else "No record yet.")
        return result
    k_all, n_all = sum(k for k, _, _ in usable), sum(n for _, n, _ in usable)
    result["rate"], result["interval"] = round(k_all / n_all, 4), _wilson(k_all, n_all)
    for grouping, title in groupings.items():
        sums = defaultdict(lambda: [0, 0, 0])
        for k, n, by in usable:
            name = by.get(grouping) or NOT_RECORDED
            sums[name][0] += k
            sums[name][1] += n
            sums[name][2] += 1
        groups = []
        for name, (k, n, records) in sorted(sums.items(), key=lambda item: -item[1][2]):
            group = {"name": name, "records": records, "numerator": k, "denominator": n, "rate": round(k / n, 4)}
            if name == NOT_RECORDED:
                group["verdict"] = NOT_RECORDED
            elif records < minimum:
                group["verdict"] = "too few cases"
            else:
                low, high = group["interval"] = _wilson(k, n)
                group["verdict"] = "higher" if low > result["rate"] else "lower" if high < result["rate"] else \
                    "no clear difference"
            groups.append(group)
        result["groups"][grouping] = {"title": title, "groups": groups}
    return result


def _month(value) -> Optional[str]:
    return value.strftime("%Y-%m") if value else None


def lab_quality(db: Session, organization_id: int) -> dict:
    """Every laboratory rate FR8.1 names, for one organization (voided records are left out by the data layer)."""
    from ml.qc.config import MIN_GROUP_CASES  # FR8.13's minimum, the one QC uses

    def name(person) -> Optional[str]:
        return person.name if person is not None else None

    opu = db.query(OPUSession).filter(OPUSession.organization_id == organization_id).all()
    ivm = db.query(IVMBatch).filter(IVMBatch.organization_id == organization_id).all()
    ivf = db.query(IVFBatch).filter(IVFBatch.organization_id == organization_id).all()
    by_operator = {"operator": "Operator", "period": "Month"}
    by_lab = {"operator": "Embryologist", "medium": "Culture medium", "period": "Month"}
    measures = [
        _measure("opu_recovery", "OPU recovery rate", "oocytes recovered per follicle aspirated",
                 [(s.oocytes_recovered, s.total_follicles, {"operator": name(s.technician), "period": _month(s.opu_date)})
                  for s in opu], by_operator, MIN_GROUP_CASES),
        _measure("maturation", "Maturation rate", "mature oocytes per oocyte put to IVM",
                 [(b.mature_oocytes_out, b.oocytes_in, {"operator": name(b.embryologist), "period": _month(b.ivm_date)})
                  for b in ivm], by_operator, MIN_GROUP_CASES),
        _measure("cleavage", "Cleavage rate", "cleaved embryos per oocyte put to IVF",
                 [(b.cleaved_embryos, b.oocytes_used, {"operator": name(b.embryologist), "medium": b.culture_media,
                                                        "period": _month(b.ivf_date)}) for b in ivf], by_lab,
                 MIN_GROUP_CASES),
        _measure("blastocyst", "Blastocyst rate", "blastocysts per oocyte put to IVF",
                 [(b.blastocysts, b.oocytes_used, {"operator": name(b.embryologist), "medium": b.culture_media,
                                                    "period": _month(b.ivf_date)}) for b in ivf], by_lab,
                 MIN_GROUP_CASES),
    ]
    return {"minimum": MIN_GROUP_CASES, "measures": measures,
            "note": "A group is higher or lower only when its whole 95% interval lies above or below the laboratory's "
                    "own rate; under the minimum it is listed as too few cases, never judged."}
