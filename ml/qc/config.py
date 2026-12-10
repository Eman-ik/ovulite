"""Quality control's settings (SRS FR8.2, BR8.2, Appendix F; Phase 7f, DEC-144).

The constants are changed by a release; the baseline period and the known seasons by the deployment (FR8.15). Every
run records the settings it used (`Settings.as_dict()`, kept in `qc_runs`).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
ML_DIR = Path(__file__).resolve().parent.parent
QC_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = ML_DIR / "artifacts" / "qc"
DATA_CSV = PROJECT_ROOT / "docs" / "dataset" / "ET Summary - ET Data.csv"

SEED = 42

# ── Multivariate: Isolation Forest ───────────────────────────────────────────────────────────────────────────────────
# The forest learns what ordinary months look like (IFOREST_REFERENCE of them, simulated around the baseline), not the
# months it judges: trained on a dozen months it flagged a fixed tenth of them whatever they held. IFOREST_CONTAMINATION
# is the share of ordinary months beyond its line. 0.005, by simulation: 0.4 to 0.5% of ordinary months are flagged, and
# 97 to 100% of months with one measure 3.5 spreads off.
IFOREST_CONTAMINATION = 0.005
IFOREST_N_ESTIMATORS = 200
IFOREST_MAX_SAMPLES = 256
IFOREST_REFERENCE = 2000

# ── Control charts: EWMA (gradual drift) and CUSUM (small sustained shifts) ──────────────────────────────────────────
EWMA_LAMBDA = 0.2
EWMA_SIGMA_MULTIPLIER = 3.0
CUSUM_ALLOWANCE = 0.5   # k, in spreads
CUSUM_THRESHOLD = 5.0   # h, in spreads

# ── Robust z-score: distance from the median, in robust spreads (1.4826 x the median absolute deviation) ─────────────
ROBUST_Z_THRESHOLD = 3.5

# ── Severity (FR8.3): Critical from this many of the three methods, Warning from one. There is no Info. ──────────────
CRITICAL_METHODS = 2
SEVERITY_LEVELS = ["warning", "critical"]

# ── How much data ────────────────────────────────────────────────────────────────────────────────────────────────────
# FR8.13: an operator's month, a medium's month (or an operator or a protocol in all) with fewer cases than this is
# left out of the anomaly flags and listed as "too few cases". Appendix F: 10 (proposed).
MIN_GROUP_CASES = 10
# FR8.8: a run stops, saying why, with fewer operator months than this: an operator's month with at least one transfer
# counts (owner, 10 December 2026, DEC-177); MIN_GROUP_CASES still decides which months are judged.
MIN_OBSERVATIONS = 12
MIN_MONTHLY_RECORDS = 3   # the programme's month enters its chart with at least this many transfers
# A chart tests points against a baseline estimated from the same series, so a short one flags its own noise.
MIN_CHART_PERIODS = 8
# What is ordinary (a median and a spread) is not estimated from fewer observations than this.
MIN_BASELINE = 8
# FR8.15: a known season is compared with its own baseline once the baseline holds it in this many different years.
SEASON_MIN_YEARS = 2

_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class SettingsError(ValueError):
    """A deployment setting quality control cannot read; the run stops and says which."""


@dataclass(frozen=True)
class Settings:
    baseline_from: Optional[str] = None   # YYYY-MM; None: from the first month on record
    baseline_to: Optional[str] = None
    seasons: tuple = ()                   # ((name, first month, last month), ...)

    def in_baseline(self, period: str) -> bool:
        return (self.baseline_from is None or period >= self.baseline_from) and \
            (self.baseline_to is None or period <= self.baseline_to)

    def season(self, period: str) -> tuple[Optional[str], Optional[int]]:
        """The known season a month is in, and the year that season began; (None, None) in none."""
        year, month = int(period[:4]), int(period[5:7])
        for name, first, last in self.seasons:
            if first <= last and first <= month <= last:
                return name, year
            if first > last and (month >= first or month <= last):
                return name, year if month >= first else year - 1
        return None, None

    def baseline_text(self) -> str:
        if self.baseline_from is None and self.baseline_to is None:
            return "every month on record"
        return f"{self.baseline_from or 'the first month'} to {self.baseline_to or 'the last month'}"

    def seasons_text(self) -> str:
        return "; ".join(f"{name} (months {first} to {last})" for name, first, last in self.seasons) or "none declared"

    def as_dict(self) -> dict:
        """Everything that decides what a run finds (BR8.2: recorded with each run)."""
        return {
            "isolation_forest": {"contamination": IFOREST_CONTAMINATION, "trees": IFOREST_N_ESTIMATORS,
                                 "sample": IFOREST_MAX_SAMPLES, "ordinary_months": IFOREST_REFERENCE, "seed": SEED},
            "control_chart": {"ewma_weight": EWMA_LAMBDA, "ewma_limit": EWMA_SIGMA_MULTIPLIER,
                              "cusum_allowance": CUSUM_ALLOWANCE, "cusum_limit": CUSUM_THRESHOLD,
                              "minimum_months": MIN_CHART_PERIODS},
            "robust_z": {"limit": ROBUST_Z_THRESHOLD},
            "critical_from_methods": CRITICAL_METHODS,
            "minimum_cases": MIN_GROUP_CASES, "minimum_observations": MIN_OBSERVATIONS,
            "minimum_month_records": MIN_MONTHLY_RECORDS, "minimum_baseline": MIN_BASELINE,
            "baseline": {"from": self.baseline_from, "to": self.baseline_to},
            "seasons": [list(s) for s in self.seasons], "season_minimum_years": SEASON_MIN_YEARS,
        }


def load_settings(env: Optional[Mapping[str, str]] = None) -> Settings:
    """The deployment's settings: OVULITE_QC_BASELINE_FROM, OVULITE_QC_BASELINE_TO (YYYY-MM) and OVULITE_QC_SEASONS
    ("hot:5-9;cold:12-2", a name and its months). A value that cannot be read stops the run, never half-applies."""
    env = os.environ if env is None else env
    months = {}
    for key in ("OVULITE_QC_BASELINE_FROM", "OVULITE_QC_BASELINE_TO"):
        value = (env.get(key) or "").strip() or None
        if value is not None and not _MONTH.match(value):
            raise SettingsError(f"{key} is not a month written YYYY-MM.")
        months[key] = value
    first, last = months["OVULITE_QC_BASELINE_FROM"], months["OVULITE_QC_BASELINE_TO"]
    if first and last and first > last:
        raise SettingsError("OVULITE_QC_BASELINE_FROM is after OVULITE_QC_BASELINE_TO.")
    seasons, taken = [], set()
    for part in filter(None, (p.strip() for p in (env.get("OVULITE_QC_SEASONS") or "").split(";"))):
        match = re.match(r"^([A-Za-z][A-Za-z ]{0,30}):(\d{1,2})-(\d{1,2})$", part)
        if not match or not all(1 <= int(m) <= 12 for m in match.groups()[1:]):
            raise SettingsError("OVULITE_QC_SEASONS is not written as name:first-last, for example hot:5-9;cold:12-2.")
        a, b = int(match.group(2)), int(match.group(3))
        covered = set(range(a, b + 1)) if a <= b else set(range(a, 13)) | set(range(1, b + 1))
        if covered & taken:
            raise SettingsError("OVULITE_QC_SEASONS names one month in two seasons.")
        taken |= covered
        seasons.append((match.group(1).strip(), a, b))
    return Settings(first, last, tuple(seasons))
