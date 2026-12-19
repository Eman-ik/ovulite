"""The counts behind the analysis pages, under the dashboard's filters (DEC-193, 19 December 2026).

Every figure on Analytics is worked out in the browser from what this returns: counts of transfers by day, by group and
by pairs of groups, never a record. A group's counts are the first check's as `outcome_counts.first_check()` makes them
(lost to follow-up or failed first, then Pregnant, Open, Recheck, else awaiting), with the second check's for those
pregnant at the first. Since DEC-193 the names of farms, staff, sires, donors and clients are on these counts for every
reader of the analysis pages (administrators and researchers); the researcher's files stay coded (`names_hidden`).

The laboratory's rates are ratios over OPU sessions: the oocytes of one session are not independent, so their 95%
intervals treat each session as one unit (a ratio estimate with sessions as clusters).
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date
from typing import Callable, Iterable, Optional

from sqlalchemy.orm import Session

from app.models.client import Client
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.laboratory import Laboratory
from app.models.opu_session import OPUSession
from app.models.opu_session_donor import OPUSessionDonor
from app.models.recipient import Recipient
from app.services.comparisons import TECHNICIAN_MIN_RESULTS
from app.services.pregnancy_results import OPEN, PREGNANT, RECHECK, normalize_pregnancy_result
from app.services.transfer_filters import DashboardFilterValues, fetch_transfers
from app.services.transfer_labels import failed

NOT_RECORDED = "Not recorded"
FIELDS = ("N", "k", "n", "wait", "re", "lost", "failed", "k2", "n2", "wait2")


def _empty() -> dict:
    return dict.fromkeys(FIELDS, 0)


def outcome(t: ETTransfer) -> tuple[str, Optional[str]]:
    """The transfer's first-check state (preg, open, re, wait, lost) and, when pregnant, its second (held, not, wait)."""
    if getattr(t, "follow_up_lost_on", None) is not None:
        return ("failed" if failed(t) else "lost"), None
    first = normalize_pregnancy_result(t.pc1_result)
    if first == PREGNANT:
        second = normalize_pregnancy_result(t.pc2_result)
        return "preg", "held" if second == PREGNANT else "not" if second == OPEN else "wait"
    if first == OPEN:
        return "open", None
    if first == RECHECK:
        return "re", None
    return "wait", None


def _add(c: dict, state: tuple[str, Optional[str]]) -> None:
    first, second = state
    c["N"] += 1
    if first == "preg":
        c["k"] += 1
        c["n"] += 1
        if second == "held":
            c["k2"] += 1
            c["n2"] += 1
        elif second == "not":
            c["n2"] += 1
        else:
            c["wait2"] += 1
    elif first == "open":
        c["n"] += 1
    elif first == "re":
        c["re"] += 1
    elif first == "lost":
        c["lost"] += 1
    elif first == "failed":
        c["failed"] += 1
    else:
        c["wait"] += 1


def _cl_band(mm) -> Optional[str]:
    if mm is None:
        return None
    v = float(mm)
    return "under 10" if v < 10 else "10–13" if v < 13 else "13–16" if v < 16 else "16–19" if v < 19 else "19 or more"


def _bcs_band(score) -> Optional[str]:
    if score is None:
        return None
    v = float(score)
    return "≤ 3.0" if v <= 3.0 else "3.25" if v <= 3.25 else "3.5" if v <= 3.5 else "≥ 3.75"


def _farm(t: ETTransfer) -> Optional[str]:
    return (t.farm.name if t.farm is not None else None) or t.farm_location


def _protocol(t: ETTransfer) -> Optional[str]:
    if t.protocol is None:
        return None
    return "Natural heat" if t.protocol.name in ("Natural", "Natural heat") else t.protocol.name


def _heat(t: ETTransfer) -> Optional[str]:
    return None if t.heat_observed is None else "Heat seen" if t.heat_observed else "No heat seen"


def _e(t: ETTransfer):
    return t.embryo


DIMENSIONS: dict[str, Callable[[ETTransfer], Optional[str]]] = {
    "donor_breed": lambda t: _e(t).donor.breed if _e(t) and _e(t).donor else None,
    "recipient_breed": lambda t: t.recipient.breed if t.recipient else None,
    "cow_or_heifer": lambda t: t.recipient.cow_or_heifer if t.recipient else None,
    "protocol": _protocol,
    "fresh_or_frozen": lambda t: _e(t).fresh_or_frozen if _e(t) else None,
    "embryo_grade": lambda t: f"Grade {_e(t).grade}" if _e(t) and _e(t).grade is not None else None,
    "embryo_stage": lambda t: f"Stage {_e(t).stage}" if _e(t) and _e(t).stage is not None else None,
    "heat": _heat,
    "cl_side": lambda t: t.cl_side,
    "cl_size": lambda t: _cl_band(t.cl_measure_mm),
    "body_condition": lambda t: _bcs_band(t.bc_score),
    "farm": _farm,
    "sire": lambda t: _e(t).sire.name if _e(t) and _e(t).sire else None,
    "donor": lambda t: _e(t).donor.tag_id if _e(t) and _e(t).donor else None,
    "client": lambda t: t.client.name if t.client else None,
    "technician": lambda t: t.technician.name if t.technician else None,
}
PAIRS = {"technician_day": ("technician", None), "farm_day": ("farm", None), "technician_protocol": ("technician", "protocol")}


def transfers(db: Session, org_id: int, f: DashboardFilterValues, start: date, end: date) -> dict:
    # The transfers' recipients, farms and clients read once each, so the links below are found without a query per row.
    for model in (Recipient, Laboratory, Client):
        db.query(model).filter(model.organization_id == org_id).all()
    rows = fetch_transfers(db, org_id, f, start, end)
    states = [(t, outcome(t)) for t in rows]
    total, days = _empty(), defaultdict(_empty)
    groups: dict[str, dict] = {d: defaultdict(_empty) for d in DIMENSIONS}
    pairs: dict[str, dict] = {p: defaultdict(_empty) for p in PAIRS}
    first_days, second_days = defaultdict(int), defaultdict(int)
    orders = 0
    for t, s in states:
        _add(total, s)
        ff = DIMENSIONS["fresh_or_frozen"](t) or NOT_RECORDED
        _add(days[(t.et_date.isoformat(), ff)], s)
        keys = {name: (fn(t) or NOT_RECORDED) for name, fn in DIMENSIONS.items()}
        for name, key in keys.items():
            _add(groups[name][key], s)
        for name, (a, b) in PAIRS.items():
            if keys[a] == NOT_RECORDED:
                continue
            other = t.et_date.isoformat() if b is None else keys[b]
            if b is not None and other == NOT_RECORDED:
                continue
            _add(pairs[name][(keys[a], other)], s)
        if t.pc1_date and t.et_date and t.pc1_date >= t.et_date:
            first_days[(t.pc1_date - t.et_date).days] += 1
        if t.pc2_date and t.et_date and t.pc2_date >= t.et_date:
            second_days[(t.pc2_date - t.et_date).days] += 1
        orders += 1 if t.order_line_id is not None else 0
    _fold_few_technicians(groups, pairs)
    dates = sorted(t.et_date for t in rows)
    return {
        "window": {"from": start.isoformat(), "to": end.isoformat(), "first": dates[0].isoformat() if dates else None,
                   "last": dates[-1].isoformat() if dates else None},
        "total": total, "for_orders": orders,
        "days": [{"date": d, "ff": ff, **c} for (d, ff), c in sorted(days.items())],
        "groups": {name: sorted(({"key": k, **c} for k, c in g.items()), key=lambda r: (-r["n"], -r["N"], r["key"]))
                   for name, g in groups.items()},
        "pairs": {name: [{"a": a, "b": b, **c} for (a, b), c in sorted(g.items())] for name, g in pairs.items()},
        "check_days": {"first": sorted(first_days.items()), "second": sorted(second_days.items())},
    }


FEW_TECHNICIANS = "Technicians with fewer than 20 results"


def _fold_few_technicians(groups: dict, pairs: dict) -> None:
    """FR7.27: a technician with fewer than `TECHNICIAN_MIN_RESULTS` first-check results is not named; their transfers
    are one group, and they are left out of the pairs."""
    tech = groups["technician"]
    few = [k for k, c in tech.items() if k != NOT_RECORDED and c["n"] < TECHNICIAN_MIN_RESULTS]
    if not few:
        return
    folded = _empty()
    for k in few:
        for f, v in tech.pop(k).items():
            folded[f] += v
    tech[FEW_TECHNICIANS] = folded
    for name in ("technician_day", "technician_protocol"):
        for key in [key for key in pairs[name] if key[0] in few]:
            del pairs[name][key]


# ── The laboratory ─────────────────────────────────────────

def _session_sum(batches: list[IVFBatch], field: str) -> Optional[int]:
    """A session's count: the sum over its batches, or None when a batch does not record it (never a partial sum)."""
    values = [getattr(b, field) for b in batches]
    return None if not values or any(v is None for v in values) else sum(values)


def cluster_rate(pairs: Iterable[tuple[int, int]]) -> dict:
    """Σk/Σn over sessions with its 95% interval, each session one unit (ratio estimator, sessions as clusters)."""
    w = [(k, n) for k, n in pairs if n]
    K, N, m = sum(k for k, _ in w), sum(n for _, n in w), len(w)
    if not N:
        return {"k": 0, "n": 0, "s": 0, "p": None, "lo": None, "hi": None}
    p = K / N
    if m < 2:
        return {"k": K, "n": N, "s": m, "p": p, "lo": None, "hi": None}
    se = math.sqrt(sum((k - p * n) ** 2 for k, n in w) / (N * N) * m / (m - 1))
    return {"k": K, "n": N, "s": m, "p": p, "lo": max(0.0, p - 1.96 * se), "hi": min(1.0, p + 1.96 * se)}


LAB_FILTERS = ("date_from", "date_to", "farm_location", "donor_id", "sire_id", "embryologist_id")


def laboratory(db: Session, org_id: int, f: DashboardFilterValues, start: Optional[date], end: Optional[date]) -> dict:
    """OPU sessions and their IVF batches under the filters that apply to them (`LAB_FILTERS`; a sire or an embryologist
    keeps the sessions with such a batch, counted on those batches only)."""
    q = db.query(OPUSession).filter(OPUSession.organization_id == org_id)
    if start is not None:
        q = q.filter(OPUSession.opu_date >= start)
    if end is not None:
        q = q.filter(OPUSession.opu_date <= end)
    if f.farm_location:
        q = q.filter(OPUSession.farm_location == f.farm_location)
    if f.donor_id:
        q = q.filter(OPUSession.donor_links.any(OPUSessionDonor.donor_id == f.donor_id))
    sessions = q.all()
    by_session: dict[int, list[IVFBatch]] = defaultdict(list)
    ids = [s.opu_id for s in sessions]
    if ids:
        bq = db.query(IVFBatch).filter(IVFBatch.organization_id == org_id, IVFBatch.opu_id.in_(ids))
        if f.sire_id:
            bq = bq.filter(IVFBatch.sire_id == f.sire_id)
        if f.embryologist_id:
            bq = bq.filter(IVFBatch.embryologist_id == f.embryologist_id)
        for b in bq.all():
            by_session[b.opu_id].append(b)
    if f.sire_id or f.embryologist_id:
        sessions = [s for s in sessions if by_session.get(s.opu_id)]
    rows = []
    for s in sessions:
        bs = by_session.get(s.opu_id, [])
        media = {b.culture_media for b in bs if b.culture_media}
        rows.append({"month": s.opu_date.strftime("%Y-%m"), "rec": s.oocytes_recovered, "used": _session_sum(bs, "oocytes_used"),
                     "mat": _session_sum(bs, "mature_oocytes"), "clv": _session_sum(bs, "cleaved_embryos"),
                     "bl": _session_sum(bs, "blastocysts"), "batches": len(bs), "medium": media.pop() if len(media) == 1 else None})

    def rate(list_, num: str) -> dict:
        return cluster_rate((r[num], r["used"]) for r in list_ if r[num] is not None and r["used"])

    recs = sorted(r["rec"] for r in rows if r["rec"] is not None)
    histogram = defaultdict(int)
    for v in recs:
        histogram[v] += 1
    months = defaultdict(list)
    for r in rows:
        months[r["month"]].append(r)
    by_month = []
    for m, list_ in sorted(months.items()):
        rec = [r["rec"] for r in list_ if r["rec"] is not None]
        by_month.append({"month": m, "sessions": len(list_), "rec_mean": sum(rec) / len(rec) if rec else None, "rec_sessions": len(rec),
                         "mat": rate(list_, "mat"), "clv": rate(list_, "clv"), "bl": rate(list_, "bl")})
    media = defaultdict(list)
    for r in rows:
        if r["medium"]:
            media[r["medium"]].append(r)
    return {
        "filters_applied": list(LAB_FILTERS),
        "opu_sessions": len(rows), "ivf_batches": sum(r["batches"] for r in rows),
        "with_oocyte_count": len(recs), "oocytes": sum(recs), "oocytes_median": recs[len(recs) // 2] if recs else None,
        "oocytes_per_session": sorted(histogram.items()),
        "mat": rate(rows, "mat"), "clv": rate(rows, "clv"), "bl": rate(rows, "bl"),
        "by_month": by_month,
        "by_medium": sorted(({"key": k, **rate(v, "bl")} for k, v in media.items()), key=lambda r: -r["n"]),
    }
