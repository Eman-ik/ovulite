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
                off = low > result["rate"] or high < result["rate"]
                if grouping == "operator":  # SRS FR7.27: a person is "worth reviewing", and the cases are not adjusted
                    group["verdict"] = "worth reviewing" if off else "no clear difference"
                else:
                    group["verdict"] = "higher" if low > result["rate"] else "lower" if off else "no clear difference"
            groups.append(group)
        result["groups"][grouping] = {"title": title, "groups": groups}
    return result


def _month(value) -> Optional[str]:
    return value.strftime("%Y-%m") if value else None


def _records(db: Session, organization_id: int) -> list[tuple]:
    """(measure, group of operators, numerator, denominator, operator record, medium, date) of every record, an operator and a
    medium under the name their history is counted with (FR8.16)."""
    from app.services import one_history

    people, names = one_history.operators(db, organization_id), one_history.media(db, organization_id)
    opu = db.query(OPUSession).filter(OPUSession.organization_id == organization_id).all()
    ivm = db.query(IVMBatch).filter(IVMBatch.organization_id == organization_id).all()
    ivf = db.query(IVFBatch).filter(IVFBatch.organization_id == organization_id).all()
    rows = [("opu_recovery", s.oocytes_recovered, s.total_follicles, people.get(s.technician_id), None, s.opu_date) for s in opu]
    rows += [("maturation", b.mature_oocytes_out, b.oocytes_in, people.get(b.embryologist_id), None, b.ivm_date) for b in ivm]
    for measure, field in (("cleavage", "cleaved_embryos"), ("blastocyst", "blastocysts")):
        rows += [(measure, getattr(b, field), b.oocytes_used, people.get(b.embryologist_id),
                  one_history.medium_name(b.culture_media, names), b.ivf_date) for b in ivf]
    return rows


GROUPS = {"opu_recovery": "OPU, by operator", "maturation": "culture, by operator", "cleavage": "culture, by operator",
          "blastocyst": "culture, by operator"}
MEDIA_GROUP = "culture, by medium"


def observations(db: Session, organization_id: int) -> tuple[list, dict]:
    """The laboratory's observations for quality control (Phase 7f): an operator's month and a medium's month, each with at
    least `MIN_GROUP_CASES` records holding both numbers; and the months left out, listed (FR8.13)."""
    from ml.qc.config import MIN_GROUP_CASES
    from ml.qc.detect import MEDIUM, OPERATOR, Observation

    cells: dict = defaultdict(lambda: [0, 0, 0])
    for measure, k, n, person, medium, when in _records(db, organization_id):
        if k is None or not n or not 0 <= k <= n or when is None:
            continue
        subjects = []
        if person is not None:
            subjects.append((GROUPS[measure], OPERATOR, f"technician:{person.technician_id}", person.name))
        if medium is not None:
            subjects.append((MEDIA_GROUP, MEDIUM, f"medium:{medium.lower()}", medium))
        for subject in subjects:
            cell = cells[(*subject, measure, _month(when))]
            cell[0] += k
            cell[1] += n
            cell[2] += 1
    found, few = [], {"laboratory_operator_months": {}, "media_months": {}}
    for (group, kind, key, name, measure, period), (k, n, records) in sorted(cells.items()):
        if records >= MIN_GROUP_CASES:
            found.append(Observation(group, kind, key, name, measure, period, k / n, n, records))
        else:
            listed = few["laboratory_operator_months" if kind == OPERATOR else "media_months"]
            listed[f"{name}, {period}"] = max(records, listed.get(f"{name}, {period}", 0))
    return found, {k: [{"name": n, "cases": c} for n, c in v.items()] for k, v in few.items()}


def lab_quality(db: Session, organization_id: int, operators: bool = True) -> dict:
    """Every laboratory rate FR8.1 names, for one organization (voided records are left out by the data layer). The groups by
    operator only for a reader who may see them (FR7.27); theirs is "worth reviewing", never higher or lower."""
    from ml.qc.config import MIN_GROUP_CASES  # FR8.13's minimum, the one QC uses

    records = _records(db, organization_id)
    shown = {"operator": "Operator"} if operators else {}
    by_operator, by_lab = {**shown, "period": "Month"}, {**shown, "medium": "Culture medium", "period": "Month"}

    def rows(measure: str) -> list:
        return [(k, n, {"operator": person.name if person else None, "medium": medium, "period": _month(when)})
                for m, k, n, person, medium, when in records if m == measure]

    measures = [_measure(key, label, of, rows(key), groupings, MIN_GROUP_CASES) for key, label, of, groupings in (
        ("opu_recovery", "OPU recovery rate", "oocytes recovered per follicle aspirated", by_operator),
        ("maturation", "Maturation rate", "mature oocytes per oocyte put to IVM", by_operator),
        ("cleavage", "Cleavage rate", "cleaved embryos per oocyte put to IVF", by_lab),
        ("blastocyst", "Blastocyst rate", "blastocysts per oocyte put to IVF", by_lab))]
    return {"minimum": MIN_GROUP_CASES, "measures": measures,
            "note": "A group is higher or lower only when its whole 95% interval lies above or below the laboratory's "
                    "own rate; under the minimum it is listed as too few cases, never judged. "
                    + ("Operators are not adjusted for the cases they had: \"worth reviewing\" is a question, not a "
                       "finding." if operators else
                       "Figures by operator are for administrators and researchers (SRS FR7.27).")}
