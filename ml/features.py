"""Canonical, leakage-safe feature preparation for pregnancy prediction."""

import re

import numpy as np
import pandas as pd

from ml.config import CATEGORICAL_FEATURES, DATA_CSV, NUMERIC_FEATURES, TARGET_COL


_COL_MAP = {
    "# ET": "et_number",
    "ET Date": "et_date",
    "Customer ID": "customer_id",
    "ET Location (recipient farm)": "farm_location",
    "ET Location": "farm_location",
    "Recipient ID": "recipient_tag",
    "Cow/Heifer": "cow_or_heifer",
    "BC Score": "bc_score",
    "BCScore": "bc_score",
    "CL Side": "cl_side",
    "CL measure (mm)": "cl_measure_mm",
    "Protocol": "protocol_name",
    "Fresh or Frozen": "fresh_or_frozen",
    "ET Tech": "technician_name",
    "Embryo Stage 4-8": "embryo_stage",
    "Embryo Grade": "embryo_grade",
    "Heat day": "heat_day",
    "1st PC Result": "pc1_result",
    "2nd PC Result": "pc2_result",
    "OPU Date": "opu_date",
    "Donor": "donor_tag",
    "Donor Breed": "donor_breed",
    "Donor BW EPD": "donor_bw_epd",
    "SIRE BW EPD": "sire_bw_epd",
    "Semen type": "semen_type",
}


def load_raw_csv(csv_path: str | None = None) -> pd.DataFrame:
    """Load a dataset-folder CSV without silently coercing identifiers."""
    return pd.read_csv(csv_path or DATA_CSV, dtype=str).dropna(how="all").reset_index(drop=True)


# Whole values only, as app/services/pregnancy_results.py reads them: "Non Pregnant" is Open, never Pregnant.
_RESULTS = {"pregnant": 1, "p": 1, "positive": 1, "open": 0, "o": 0, "negative": 0, "not pregnant": 0,
            "non pregnant": 0, "nonpregnant": 0}
_RECHECK = {"recheck", "re check", "pending", "r"}


def _words(values: pd.Series) -> pd.Series:
    return values.fillna("").astype(str).str.replace(r"[\s_-]+", " ", regex=True).str.strip().str.lower()


def _target_from_result(values: pd.Series) -> pd.Series:
    return _words(values).map(_RESULTS)


def _present(values: pd.Series) -> pd.Series:
    return values.notna() & (values.astype(str).str.strip() != "")


def training_labels(df: pd.DataFrame) -> pd.Series:
    """SRS FR5.16 (Phase 4e): the label of each row that may be trained on, NaN for the others.

    Only a resolved outcome: the first check's Pregnant (1) or Open (0), or after a Recheck the second check's result.
    A Recheck with no confirmed result, a row awaiting one, a transfer lost to follow-up, a voided record and a
    synthetic one are left out; a row that is not a transfer (an insemination) is never used. A `target_pregnant`
    column that disagrees with the recorded result is refused rather than trusted. The dataset the model is trained on
    (docs/dataset/ovulite_cleaned_et_data.csv) holds transfers only, none voided, lost or synthetic; the markers are
    read wherever a dataset carries them.
    """
    if "pc1_result" in df:
        first = _target_from_result(df["pc1_result"])
        second = _target_from_result(df["pc2_result"]) if "pc2_result" in df else pd.Series(np.nan, index=df.index)
        target = first.where(~_words(df["pc1_result"]).isin(_RECHECK), second)
        if "target_pregnant" in df:
            given = pd.to_numeric(df["target_pregnant"], errors="coerce")
            both = given.notna() & target.notna()
            disagree = int((given[both] != target[both]).sum())
            if disagree:
                raise ValueError(f"target_pregnant disagrees with the recorded result in {disagree} rows")
    elif "target_pregnant" in df:
        target = pd.to_numeric(df["target_pregnant"], errors="coerce")
    else:
        raise ValueError("Dataset has neither target_pregnant nor 1st PC Result")
    excluded = pd.Series(False, index=df.index)
    for column in ("follow_up_lost_on", "voided_at"):
        if column in df:
            excluded |= _present(df[column])
    for column in ("synthetic", "is_synthetic"):
        if column in df:
            excluded |= _words(df[column]).isin({"1", "true", "yes", "1.0"})
    for column in ("provenance", "source_category", "data_origin"):
        if column in df:
            excluded |= _words(df[column]).str.contains("synthetic")
    if "record_type" in df:
        excluded |= _present(df["record_type"]) & (_words(df["record_type"]) != "transfer")
    return target.where(~excluded)


def build_feature_matrix(csv_path: str | None = None) -> pd.DataFrame:
    """Return pre-transfer features plus target, donor group, and transfer date.

    Outcome/result columns are used only to construct the label and are never
    returned as model features.
    """
    raw = load_raw_csv(csv_path)
    rename = {column: _COL_MAP[column.strip()] for column in raw.columns if column.strip() in _COL_MAP}
    df = raw.rename(columns=rename).replace(r"^\s*[.\-]?\s*$", np.nan, regex=True)

    for column in ("et_date", "opu_date"):
        if column not in df:
            df[column] = pd.NaT
        df[column] = pd.to_datetime(df[column], errors="coerce")

    df[TARGET_COL] = training_labels(df)  # SRS FR5.16: resolved outcomes only
    df = df[df[TARGET_COL].isin([0, 1]) & df["et_date"].notna()].copy()
    df[TARGET_COL] = df[TARGET_COL].astype(int)

    if "days_opu_to_et" not in df:
        df["days_opu_to_et"] = (df["et_date"] - df["opu_date"]).dt.days
    for column in NUMERIC_FEATURES:
        if column not in df:
            df[column] = np.nan
        df[column] = pd.to_numeric(df[column], errors="coerce")

    for column in CATEGORICAL_FEATURES:
        if column not in df:
            df[column] = np.nan
    if "cl_side" in df:
        cl = df["cl_side"].astype("string").str.strip().str.title()
        df["cl_side"] = cl.where(cl.isin(["Left", "Right"]))
    if "semen_type" in df:
        df["semen_type"] = df["semen_type"].apply(
            lambda value: "Sexed" if pd.notna(value) and re.search(r"pre.?sort", str(value), re.I) else value
        )

    df["bc_missing"] = df["bc_score"].isna().astype(int)
    if "donor_tag" not in df:
        df["donor_tag"] = "UNKNOWN"
    if "et_number" not in df:
        df["et_number"] = df.index.astype(str)

    columns = NUMERIC_FEATURES + CATEGORICAL_FEATURES + [
        "bc_missing", TARGET_COL, "donor_tag", "et_date", "et_number"
    ]
    return df[columns].reset_index(drop=True)


def preprocess_for_model(df, fit=True, encoder_map=None):
    """Median-impute numeric values and one-hot encode categoricals."""
    encoder_map = {} if encoder_map is None else encoder_map
    frame = df.copy()
    feature_names = []
    for column in NUMERIC_FEATURES:
        values = pd.to_numeric(frame.get(column, np.nan), errors="coerce")
        median = float(values.median()) if fit and pd.notna(values.median()) else float(encoder_map.get(f"{column}_median", 0.0))
        if fit:
            encoder_map[f"{column}_median"] = median
        frame[column] = values.fillna(median)
        feature_names.append(column)

    frame["bc_missing"] = pd.to_numeric(frame.get("bc_missing", 0), errors="coerce").fillna(0)
    feature_names.append("bc_missing")
    for column in CATEGORICAL_FEATURES:
        values = frame[column] if column in frame else pd.Series("Unknown", index=frame.index)
        values = values.fillna("Unknown").astype(str)
        categories = sorted(values.unique()) if fit else encoder_map.get(f"{column}_categories", [])
        if fit:
            encoder_map[f"{column}_categories"] = categories
        for category in categories:
            name = f"{column}__{category}"
            frame[name] = (values == category).astype(int)
            feature_names.append(name)

    X = frame[feature_names].to_numpy(dtype=np.float64)
    y = frame[TARGET_COL].to_numpy(dtype=int) if TARGET_COL in frame else np.zeros(len(frame), dtype=int)
    return X, y, feature_names, encoder_map
