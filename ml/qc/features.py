"""Quality control's input: the transfers as a frame, and the observations the methods judge (Phase 7f)."""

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
    "et_number", "et_date", "technician_key", "technician_name", "protocol_name", "donor_breed", "fresh_or_frozen", "customer_id",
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
    df["technician_key"] = column("technician_key")  # stable: a renamed operator keeps it (FR8.16)

    return df

# ── Observations (Phase 7f, DEC-144): what the three methods judge ───────────────────────────────────────────────────

# The Isolation Forest's inputs for the transfers' observations (SRS AIG-10: records, never another model's output).
feature_cols = ["z_pregnancy_rate", "z_avg_cl_measure", "z_avg_embryo_grade", "largest_distance", "total_distance"]
TRANSFERS = "transfers, by operator"
PROGRAMME_GROUP = "transfers, the programme"
NOT_RECORDED = "Unknown"  # _prepare_et_frame's word for an operator nobody recorded: not an operator


def transfer_observations(df: pd.DataFrame) -> list:
    """One observation per operator's month with at least MIN_GROUP_CASES transfers (FR8.13) and per programme's month,
    for each measure with enough recorded values: the first-check rate (Pregnant or Open only), CL size, embryo grade."""
    from .detect import OPERATOR, PROGRAMME, Observation

    if df.empty or "year_month" not in df.columns:
        return []
    df = df.dropna(subset=["year_month"])
    columns = {"pregnancy_rate": "pregnant", "avg_cl_measure": "cl_measure_mm", "avg_embryo_grade": "embryo_grade"}
    sd = {metric: float(df[c].std()) if df[c].notna().sum() > 1 else 0.0 for metric, c in columns.items()}
    found = []

    def add(part, group, kind, key, name, period, minimum):
        for metric, column in columns.items():
            values = part[column].dropna()
            if len(values) >= minimum:
                found.append(Observation(group, kind, key, name, metric, period, float(values.mean()), len(values),
                                         len(part), sd[metric]))

    keys = df["technician_key"].where(df["technician_key"].notna(), df["technician_name"])
    for (key, month), part in df.groupby([keys, "year_month"]):
        name = str(part["technician_name"].iloc[-1])
        if name != NOT_RECORDED and len(part) >= MIN_GROUP_CASES:
            add(part, TRANSFERS, OPERATOR, f"technician:{key}", name, str(month), MIN_GROUP_CASES)
    for month, part in df.groupby("year_month"):
        if len(part) >= MIN_MONTHLY_RECORDS:
            add(part, PROGRAMME_GROUP, PROGRAMME, "programme", "The programme", str(month), MIN_MONTHLY_RECORDS)
    return found


def operator_months_worked(df: pd.DataFrame) -> set[tuple[str, str, str]]:
    """FR8.8 (owner, 10 December 2026, DEC-177): every operator's month with at least one transfer counts towards the
    run's minimum, keyed as `transfer_observations` keys its observations. The minimum cases (FR8.13) still decide which
    months are judged: a month with one transfer is counted, never flagged."""
    if df.empty or "year_month" not in df.columns:
        return set()
    df = df.dropna(subset=["year_month"])
    keys = df["technician_key"].where(df["technician_key"].notna(), df["technician_name"])
    return {(TRANSFERS, f"technician:{key}", str(month)) for (key, month), part in df.groupby([keys, "year_month"])
            if str(part["technician_name"].iloc[-1]) != NOT_RECORDED}


def too_few_cases(df: pd.DataFrame) -> dict:
    """SRS FR8.13, AT-50: the technicians, protocols and technicians' months left out of the anomaly flags because they
    have fewer than MIN_GROUP_CASES transfers, each with its count, so a screen lists them as "too few cases" instead of
    leaving them silently out."""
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
