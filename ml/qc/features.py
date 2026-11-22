"""QC feature engineering (ROADMAP task 4.1).

Computes technician-level, protocol-level, temporal, and batch-level
quality metrics from ET transfer data for anomaly detection.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from .config import DATA_CSV, MIN_GROUP_CASES, MIN_MONTHLY_RECORDS

logger = logging.getLogger(__name__)


def load_et_data(csv_path: Path | None = None) -> pd.DataFrame:
    """Load and clean ET transfer data for QC analysis.
    
    Maps raw CSV column names to internal canonical names.
    Handles trailing spaces and special characters in headers.
    """
    path = csv_path or DATA_CSV
    if not path.exists():
        raise FileNotFoundError(f"Data CSV not found at {path}")

    df = pd.read_csv(str(path), dtype=str)
    df = df.dropna(how="all").reset_index(drop=True)
    df = df.replace(".", None)
    if "# ET" in df.columns:
        df["et_number"] = df["# ET"]

    # Column mapping: raw CSV header -> internal name
    col_map = {
        "CL measure (mm)": "cl_measure_mm",
        "CL Measure (mm)": "cl_measure_mm",
        "Embryo Stage 4-8": "embryo_stage",
        "Embryo Grade": "embryo_grade",
        "BCScore": "bc_score",
        "BC Score": "bc_score",
        "Heat day": "heat_day",
        "ET Tech": "technician_name",
        "Protocol": "protocol_name",
        "Donor Breed": "donor_breed",
        "Donor": "donor_tag",
        "Fresh or Frozen": "fresh_or_frozen",
        "Customer ID": "customer_id",
        "CL Side": "cl_side",
        "1st PC Result": "pc1_result",
        "ET Date": "et_date",
        "SIRE Name": "sire_name",
        "SIRE Breed": "sire_breed",
        "SIRE BW EPD": "sire_bw_epd",
        "CLIENT ": "client_id",
        "OPU Date": "opu_date",
        "Semen type": "semen_type",
    }

    # Apply mapping for known columns
    for raw_col, internal_col in col_map.items():
        for col in df.columns:
            if col.strip() == raw_col:
                df[internal_col] = df[col]
                break

    return _prepare_et_frame(df)


# Columns frame_from_records accepts; anything else in a record is ignored.
RECORD_COLUMNS = (
    "et_number", "et_date", "technician_name", "protocol_name", "donor_breed", "fresh_or_frozen", "customer_id",
    "semen_type", "cl_side", "embryo_stage", "embryo_grade", "cl_measure_mm", "bc_score", "heat_day", "pc1_result",
)


def frame_from_records(records: list[dict]) -> pd.DataFrame:
    """The frame load_et_data builds, from records already named canonically (one dict per transfer).

    Used for the organization's own transfers read from the database (backend/app/services/qc_data.py). A field
    with no recorded value stays missing; nothing is filled in beyond what load_et_data does for the CSV.
    """
    df = pd.DataFrame.from_records(list(records), columns=list(RECORD_COLUMNS))
    return _prepare_et_frame(df)


def _prepare_et_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Parse canonically named columns into the types the QC features expect."""
    # A missing column must come back as a Series, not as the scalar default.
    # ``df.get("x", "")`` hands back the string, and the next ``.fillna`` or
    # ``to_numeric`` then dies on it — so a CSV lacking any one of these columns
    # took the whole loader down rather than loading what it did have.
    def column(name: str) -> pd.Series:
        if name in df.columns:
            return df[name]
        return pd.Series([None] * len(df), index=df.index, dtype=object)

    # Parse numeric columns
    df["et_number"] = pd.to_numeric(column("et_number"), errors="coerce")
    for name in ("embryo_stage", "embryo_grade", "cl_measure_mm", "bc_score", "heat_day"):
        df[name] = pd.to_numeric(column(name), errors="coerce")

    # Parse categorical columns
    for name in (
        "technician_name", "protocol_name", "donor_breed", "fresh_or_frozen",
        "customer_id", "semen_type", "cl_side",
    ):
        df[name] = column(name).fillna("Unknown").astype(str).str.strip()

    # Parse pregnancy outcome. to_numeric: from pandas 3.1, mapping an empty string column keeps the string dtype,
    # and its mean() then raises (an organization with no transfers broke every QC endpoint in CI).
    df["pregnant"] = pd.to_numeric(
        column("pc1_result").fillna("").astype(str).str.strip().map(
            {"Pregnant": 1, "P": 1, "Open": 0, "O": 0, "Recheck": np.nan, "R": np.nan}
        ),
        errors="coerce",
    ).astype("float64")

    # Parse dates
    df["et_date"] = pd.to_datetime(column("et_date"), errors="coerce", format="ISO8601")  # BR8.1: never day-first
    df["year_month"] = df["et_date"].dt.to_period("M")

    return df


# ═══════════════════════════════════════════════════════════
# Technician-level features (Task 4.1)
# ═══════════════════════════════════════════════════════════

def compute_technician_stats(df: pd.DataFrame) -> pd.DataFrame:
    """Compute per-technician quality metrics.

    Returns DataFrame with columns:
        technician_name, transfer_count, pregnancy_rate, avg_cl_measure,
        avg_embryo_grade, avg_bc_score, std_cl_measure, pct_heat_observed
    """
    grouped = df.groupby("technician_name")

    stats = pd.DataFrame({
        "transfer_count": grouped.size(),
        "pregnancy_rate": grouped["pregnant"].mean(),
        "avg_cl_measure": grouped["cl_measure_mm"].mean(),
        "std_cl_measure": grouped["cl_measure_mm"].std(),
        "avg_embryo_grade": grouped["embryo_grade"].mean(),
        "avg_bc_score": grouped["bc_score"].mean(),
        "avg_heat_day": grouped["heat_day"].mean(),
    }).reset_index()

    # SRS FR8.13: technicians with too few transfers are left out (listed by too_few_cases()).
    stats = stats[stats["transfer_count"] >= MIN_GROUP_CASES].copy()

    # Derived ratios
    global_preg_rate = df["pregnant"].mean()
    stats["preg_rate_vs_mean"] = stats["pregnancy_rate"] - global_preg_rate

    return stats


# ═══════════════════════════════════════════════════════════
# Protocol-level features
# ═══════════════════════════════════════════════════════════

def compute_protocol_stats(df: pd.DataFrame) -> pd.DataFrame:
    """Compute per-protocol quality metrics."""
    grouped = df.groupby("protocol_name")

    stats = pd.DataFrame({
        "transfer_count": grouped.size(),
        "pregnancy_rate": grouped["pregnant"].mean(),
        "avg_cl_measure": grouped["cl_measure_mm"].mean(),
        "avg_embryo_grade": grouped["embryo_grade"].mean(),
    }).reset_index()

    stats = stats[stats["transfer_count"] >= MIN_GROUP_CASES].copy()  # FR8.13

    global_preg_rate = df["pregnant"].mean()
    stats["preg_rate_vs_mean"] = stats["pregnancy_rate"] - global_preg_rate

    return stats


# ═══════════════════════════════════════════════════════════
# Temporal features (Task 4.1)
# ═══════════════════════════════════════════════════════════

def compute_monthly_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """Compute monthly aggregated QC metrics for control charts.

    Returns DataFrame indexed by year_month with columns:
        transfer_count, pregnancy_rate, avg_cl_measure, avg_embryo_grade,
        avg_bc_score, std_cl_measure
    """
    if df.empty or "year_month" not in df.columns:
        return pd.DataFrame(
            columns=[
                "year_month", "transfer_count", "pregnancy_rate", "avg_cl_measure",
                "std_cl_measure", "avg_embryo_grade", "avg_bc_score", "period",
            ]
        )

    valid = df.dropna(subset=["year_month"]).copy()
    grouped = valid.groupby("year_month")

    monthly = pd.DataFrame({
        "transfer_count": grouped.size(),
        "pregnancy_rate": grouped["pregnant"].mean(),
        "avg_cl_measure": grouped["cl_measure_mm"].mean(),
        "std_cl_measure": grouped["cl_measure_mm"].std(),
        "avg_embryo_grade": grouped["embryo_grade"].mean(),
        "avg_bc_score": grouped["bc_score"].mean(),
    }).reset_index()

    # Filter months with too few records
    monthly = monthly[monthly["transfer_count"] >= MIN_MONTHLY_RECORDS].copy()
    monthly = monthly.sort_values("year_month").reset_index(drop=True)

    # Convert period to string for JSON serialization
    monthly["period"] = monthly["year_month"].astype(str)

    return monthly


# ═══════════════════════════════════════════════════════════
# Batch-level features (for per-technician-per-month analysis)
# ═══════════════════════════════════════════════════════════

def compute_batch_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute technician × month batch features for Isolation Forest.

    Each row = one technician in one month.

    Returns DataFrame with columns:
        technician_name, period, transfer_count, pregnancy_rate,
        avg_cl_measure, avg_embryo_grade, z_pregnancy_rate, z_cl_measure
    """
    cols = [
        "technician_name", "year_month", "transfer_count", "pregnancy_rate",
        "avg_cl_measure", "avg_embryo_grade", "z_pregnancy_rate",
        "z_avg_cl_measure", "z_avg_embryo_grade", "period",
    ]
    if df.empty or "year_month" not in df.columns:
        return pd.DataFrame(columns=cols)

    valid = df.dropna(subset=["year_month"]).copy()
    grouped = valid.groupby(["technician_name", "year_month"])

    batch = pd.DataFrame({
        "transfer_count": grouped.size(),
        "pregnancy_rate": grouped["pregnant"].mean(),
        "avg_cl_measure": grouped["cl_measure_mm"].mean(),
        "avg_embryo_grade": grouped["embryo_grade"].mean(),
    }).reset_index()

    batch = batch[batch["transfer_count"] >= MIN_GROUP_CASES].copy()  # FR8.13: smaller months are never flagged

    # Z-score normalization against global stats
    for col in ["pregnancy_rate", "avg_cl_measure", "avg_embryo_grade"]:
        mean = batch[col].mean()
        std = batch[col].std()
        if std > 0:
            batch[f"z_{col}"] = (batch[col] - mean) / std
        else:
            batch[f"z_{col}"] = 0.0

    batch["period"] = batch["year_month"].astype(str)

    return batch


def too_few_cases(df: pd.DataFrame) -> dict:
    """SRS FR8.13, AT-50: the technicians, protocols and technicians' months left out of the anomaly flags because
    they have fewer than MIN_GROUP_CASES transfers, each with its count, so a screen lists them as "too few cases"
    instead of leaving them silently out."""
    def small(keys: list[str], name) -> list[dict]:
        if df.empty or any(k not in df.columns for k in keys):
            return []
        sizes = df.dropna(subset=keys).groupby(keys).size()
        return [{"name": name(key), "cases": int(n)} for key, n in sizes.items() if n < MIN_GROUP_CASES]
    return {
        "minimum": MIN_GROUP_CASES,
        "technicians": small(["technician_name"], lambda k: str(k[0] if isinstance(k, tuple) else k)),
        "protocols": small(["protocol_name"], lambda k: str(k[0] if isinstance(k, tuple) else k)),
        "technician_months": small(["technician_name", "year_month"], lambda k: f"{k[0]}, {k[1]}"),
    }


def build_qc_feature_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Build the full QC feature matrix for Isolation Forest input.

    Uses batch features (technician × month) with z-scored metrics.
    """
    batch = compute_batch_features(df)

    feature_cols = [
        "z_pregnancy_rate",
        "z_avg_cl_measure",
        "z_avg_embryo_grade",
        "transfer_count",
    ]

    # Fill NaN with 0 for model input
    X = batch[feature_cols].fillna(0.0)

    return X, batch
