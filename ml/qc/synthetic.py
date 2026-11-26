"""Synthetic anomalies, to check that quality control finds what is broken (SRS FR8.9, AT-5; Phase 7f).

The check runs on a copy: ordinary months (drawn from the records' own rates) are added until a run has enough
observations (FR8.8), then four months that are wrong in a known way, each a synthetic operator's, after the last month
on record, so a real operator's months are never mixed with them. An injected month counts as found when the run raises
an alert about that operator and month. It used to add its months to real operators', where 100 real transfers diluted
them, with 6 to 8 cases each, below the minimum: it could find one of three.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .config import MIN_OBSERVATIONS, SEED, Settings
from .detect import _standardise, smallest_empty_month
from .features import _prepare_et_frame, transfer_observations

ORDINARY = "Synthetic ordinary"
FAULTY = "Synthetic fault"


def inject_synthetic_anomalies(df: pd.DataFrame, seed: int = SEED) -> tuple[pd.DataFrame, list[dict]]:
    """The records with ordinary and faulty synthetic months added, and what was injected."""
    rng = np.random.default_rng(seed)

    def number(column, default):
        values = df[column].dropna() if column in df.columns else pd.Series(dtype=float)
        return float(values.mean()) if len(values) else default

    rate = min(0.9, max(0.1, number("pregnant", 0.4)))
    cl, grade = number("cl_measure_mm", 18.0), number("embryo_grade", 1.5)
    cl_sd = float(df["cl_measure_mm"].std()) if "cl_measure_mm" in df.columns and df["cl_measure_mm"].notna().sum() > 1 else 3.0
    cl_sd = cl_sd if cl_sd > 0 else 3.0
    last = df["et_date"].max() if "et_date" in df.columns and df["et_date"].notna().any() else pd.Timestamp("2026-01-15")
    rows, truth = [], []

    def month(operator: str, when: pd.Timestamp, n: int, **wrong) -> None:
        for i in range(n):
            rows.append({
                "et_date": when + pd.Timedelta(days=int(i % 25)), "technician_name": operator, "technician_key": operator,
                "pregnant": float(wrong.get("pregnant", float(rng.random() < rate))),
                "cl_measure_mm": wrong.get("cl", float(rng.normal(cl, cl_sd))),
                "embryo_grade": wrong.get("grade", float(rng.choice([1.0, 1.0, 1.0, 2.0]))),
                "protocol_name": "Synthetic", "donor_breed": "Synthetic", "fresh_or_frozen": "Fresh",
                "customer_id": "SYNTHETIC", "cl_side": "Left", "semen_type": "Unknown", "is_synthetic": True})

    observations = transfer_observations(df)
    existing = len({(o.entity_id, o.period) for o in observations if o.entity_type == "operator"})
    # A month with no pregnancy is anomalous only from a size these records' spread decides: the injected one passes it.
    rates = [o for o in observations if o.entity_type == "operator" and o.metric == "pregnancy_rate"]
    smallest = smallest_empty_month(rates) if rates and _standardise(rates, Settings()) is None else None
    empty = min(400, max(60, math.ceil(1.5 * (smallest or 0))))
    first = (last + pd.offsets.MonthBegin(1)).normalize()
    ordinary = max(0, MIN_OBSERVATIONS + 8 - existing)
    for i in range(ordinary):
        month(f"{ORDINARY} {i % 4 + 1}", first + pd.DateOffset(months=i // 4), 30)
    after = first + pd.DateOffset(months=ordinary // 4 + 1)
    faults = [("low_pregnancy_rate", empty, {"pregnant": 0.0}, f"none of {empty} transfers pregnant"),
              ("cl_measurement_drift", 15, {"cl": cl + 4 * cl_sd}, "every CL measured far larger than the records'"),
              ("grade_anomaly", 15, {"grade": 3.0}, "every embryo grade 3"),
              ("mixed_anomaly", 30, {"pregnant": 0.0, "cl": cl + 2.5 * cl_sd, "grade": 3.0},
               "no pregnancy, large CLs and grade 3 embryos")]
    for i, (kind, n, wrong, what) in enumerate(faults):
        operator = f"{FAULTY} {i + 1}"
        when = after + pd.DateOffset(months=i)
        month(operator, when, n, **wrong)
        truth.append({"type": kind, "technician": operator, "period": str(when.to_period("M")), "description": what})
    added = pd.DataFrame(rows)
    pregnant = added.pop("pregnant")
    added = _prepare_et_frame(added)
    added["pregnant"] = pregnant
    base = df.copy()
    base["is_synthetic"] = False
    out = pd.concat([base, added], ignore_index=True)
    out["year_month"] = out["et_date"].dt.to_period("M")
    return out, truth


def verify_detection(truth: list[dict], alerts: list[dict]) -> dict:
    """Which injected months the run raised an alert about, and how many other alerts it raised about operators."""
    found = {(a["entity"], a["period"]) for a in alerts if a["entity_type"] == "operator"}
    hits = [t for t in truth if (t["technician"], t["period"]) in found]
    injected = {(t["technician"], t["period"]) for t in truth}
    return {
        "detection_rate": round(len(hits) / max(len(truth), 1), 4),
        "batches_injected": len(truth), "batches_detected": len(hits),
        "detected": hits, "missed": [t for t in truth if t not in hits],
        "flagged_not_injected": len(found - injected),
    }
