"""Reproductive KPI computations (ROADMAP task 5.4).

Pregnancy rates, embryo utilization, IVF funnel metrics,
and time-series trends.
"""

import logging
from datetime import date, timedelta

import numpy as np
import pandas as pd

from ml.analytics.config import PC1_RESULTS_ARRIVE_WITHIN_DAYS

logger = logging.getLogger(__name__)


def compute_kpis(df: pd.DataFrame) -> dict:
    """Compute core reproductive KPIs from ET data.

    Returns dict with all key performance indicators.
    """
    total = len(df)
    with_outcome = df["pregnant"].notna().sum()
    pregnant = int(df["pregnant"].sum()) if "pregnant" in df.columns else 0
    open_count = int(with_outcome - pregnant)

    # Pregnancy rate
    preg_rate = round(float(pregnant / with_outcome), 4) if with_outcome > 0 else None

    # Embryo utilization (SRS FR7.1): embryos transferred / embryos available. Transfer rows alone cannot give it:
    # the embryos that were never transferred are not in them. The API fills it from the embryo records
    # (backend/app/services/analytics_data.py); this offline tool leaves it empty. It used to divide every transfer by
    # the embryos named in transfers, which read 101% once a transfer had no embryo.
    unique_embryos = df["embryo_id"].nunique() if "embryo_id" in df.columns else None
    embryo_utilization = None

    # Temporal range
    dates = pd.to_datetime(df["et_date"])
    date_range = {
        "first": str(dates.min().date()) if len(dates) > 0 else None,
        "last": str(dates.max().date()) if len(dates) > 0 else None,
        "span_months": int((dates.max() - dates.min()).days / 30.44) if len(dates) > 1 else 0,
    }

    # Entity counts
    entity_counts = {
        "donors": int(df["donor_tag"].nunique()) if "donor_tag" in df.columns else 0,
        "recipients": int(df["recipient_tag"].nunique()) if "recipient_tag" in df.columns else 0,
        "technicians": int(df["technician_name"].nunique()) if "technician_name" in df.columns else 0,
        "protocols": int(df["protocol_name"].nunique()) if "protocol_name" in df.columns else 0,
        "sires": int(df["sire_name"].nunique()) if "sire_name" in df.columns else 0,
    }

    # Fresh vs frozen
    fresh_frozen = {}
    if "fresh_or_frozen" in df.columns:
        for ff_type, group in df.groupby("fresh_or_frozen"):
            # Like the programme rate: pregnant over transfers with a result. Transfers still waiting for one (or a
            # Recheck) are not counted as failures.
            n = int(group["pregnant"].notna().sum())
            n_preg = int(group["pregnant"].sum())
            fresh_frozen[str(ff_type)] = {
                "n": n,
                "pregnant": n_preg,
                "rate": round(n_preg / n, 4) if n > 0 else None,
            }

    return {
        "total_transfers": total,
        "with_outcome": int(with_outcome),
        "pregnant": pregnant,
        "open": open_count,
        "pregnancy_rate": preg_rate,
        "embryo_utilization": embryo_utilization,
        "unique_embryos": unique_embryos,
        "date_range": date_range,
        "entity_counts": entity_counts,
        "fresh_vs_frozen": fresh_frozen,
    }


def monthly_outcome_rows(df: pd.DataFrame, as_of: date | None = None,
                         results_arrive_within_days: int = PC1_RESULTS_ARRIVE_WITHIN_DAYS) -> list[dict]:
    """One row per calendar month of transfers, oldest first (SRS FR7.21, FR7.22).

    `pregnant` is 1 (Pregnant), 0 (Open) or missing (no result yet, or Recheck). Each row counts every transfer
    (n_transfers), those with a result (n_with_result), the pregnant ones, and those awaiting a result (n_awaiting),
    which are left out of the rate. The rate is None when no transfer has a result: nothing to count is not 0%.
    `incomplete` is true while a transfer of the month from the last `results_arrive_within_days` days has no result,
    because its result may still come and the month's figures may change.
    """
    as_of = as_of or date.today()
    dates = pd.to_datetime(df["et_date"], errors="coerce")
    frame = df.loc[dates.notna()].copy()
    frame["_date"] = dates[dates.notna()]
    frame["_month"] = frame["_date"].dt.to_period("M").astype(str)
    cutoff = pd.Timestamp(as_of - timedelta(days=results_arrive_within_days))
    rows = []
    for month, group in frame.groupby("_month", sort=True):
        has_result = group["pregnant"].notna()
        n_with_result = int(has_result.sum())
        n_pregnant = int((group["pregnant"] == 1).sum())
        cl = pd.to_numeric(group["cl_measure_mm"], errors="coerce").dropna() if "cl_measure_mm" in group else pd.Series([], dtype="float64")
        rows.append({
            "month": month,
            "n_transfers": int(len(group)),
            "n_with_result": n_with_result,
            "n_pregnant": n_pregnant,
            "n_awaiting": int(len(group)) - n_with_result,
            "pregnancy_rate": round(n_pregnant / n_with_result, 4) if n_with_result else None,
            "avg_cl": round(float(cl.mean()), 1) if len(cl) else None,
            "incomplete": bool(((~has_result) & (group["_date"] >= cutoff)).any()),
        })
    return rows


def monthly_kpi_trends(df: pd.DataFrame, as_of: date | None = None,
                       results_arrive_within_days: int = PC1_RESULTS_ARRIVE_WITHIN_DAYS) -> list[dict]:
    """Monthly transfers and pregnancy rate for the whole programme: see monthly_outcome_rows."""
    return monthly_outcome_rows(df, as_of, results_arrive_within_days)


def ivf_funnel(df: pd.DataFrame) -> list[dict]:
    """The transfers' funnel (SRS FR7.3): transferred, then a first-check result recorded, then pregnant.

    Each stage is part of the one before it, so none can exceed 100% of the previous one. A CL measure or a linked
    embryo is recorded with a transfer, not a step before it: see transfer_coverage(). The funnel used to put
    "Embryos Available" and "CL Verified" before "Transferred", and showed 105.2% of the previous stage on the
    development data. Returns a list of {stage, count, rate_from_previous}.
    """
    total = int(len(df))
    with_outcome = int(df["pregnant"].notna().sum())
    pregnant = int((df["pregnant"] == 1).sum())
    funnel = [
        {"stage": "Transferred", "count": total, "rate_from_previous": None},
        {"stage": "Outcome Recorded", "count": with_outcome},
        {"stage": "Pregnant", "count": pregnant},
    ]
    for i in range(1, len(funnel)):
        prev = funnel[i - 1]["count"]
        funnel[i]["rate_from_previous"] = round(funnel[i]["count"] / prev, 4) if prev > 0 else None
    return funnel


def transfer_coverage(df: pd.DataFrame) -> list[dict]:
    """How many transfers record each item that is not a funnel stage: {label, count, total}."""
    total = int(len(df))
    return [
        {"label": label, "count": int(df[column].notna().sum()), "total": total}
        for column, label in (("embryo_id", "Embryo linked"), ("cl_measure_mm", "CL measure recorded"))
        if column in df.columns
    ]
