"""Quality control's run: observations, the three methods, the summary (SRS Module 8; Phase 7f, DEC-144).

    python -m ml.qc.run_pipeline                    # on docs/dataset's CSV, writing ml/artifacts/qc/
    python -m ml.qc.run_pipeline --with-synthetic   # the detector's self-test (FR8.9)

The API runs it on an organization's own records (backend/app/services/qc_data.py), in memory.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:  # the hints below name pandas; it is imported where the data is read
    import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

logger = logging.getLogger(__name__)
EMPTY_CHART = {"ewma": [], "cusum": [], "periods": [], "status": "insufficient_history", "periods_available": 0}


def _rate(df) -> Optional[float]:
    """Pregnant ÷ (Pregnant + Open); None when no record has a result (the mean of nothing is NaN, not JSON)."""
    if "pregnant" not in df.columns:
        return None
    rate = df["pregnant"].mean()
    return None if rate != rate else round(float(rate), 4)


def run_qc_pipeline(
    csv_path: Path | None = None,
    with_synthetic: bool = False,
    save_dir: Path | None = None,
    df: "pd.DataFrame | None" = None,
    persist: bool = True,
    extra: list | None = None,
    confound: dict | None = None,
    settings=None,
) -> dict:
    """The run over a frame (see ml.qc.features.frame_from_records) or the CSV. `extra`: the laboratory's observations.
    `confound`: FR8.17's association per group. persist=False computes in memory only, as the API does.

    Returns alerts, charts, too_few_cases and summary. A run with too little data, or with a setting it cannot read,
    has status "stopped" with its reason, and raises no alert (FR8.8)."""
    from ml.qc.config import ARTIFACTS_DIR, MIN_CHART_PERIODS, Settings, SettingsError, load_settings
    from ml.qc.detect import METRICS, OPERATOR, detect
    from ml.qc.features import load_et_data, operator_months_worked, too_few_cases, transfer_observations

    if df is None:
        df = load_et_data(csv_path)
    problem = None
    if settings is None:
        try:
            settings = load_settings()
        except SettingsError as error:
            settings, problem = Settings(), str(error)
    truth = None
    if with_synthetic:
        from ml.qc.synthetic import inject_synthetic_anomalies
        df, truth = inject_synthetic_anomalies(df)

    observations = transfer_observations(df) + list(extra or [])
    found = detect(observations, settings, confound=confound, worked=operator_months_worked(df))
    if problem:
        found.update(status="stopped", reason=f"{problem} No alert is raised until it is corrected.", alerts=[],
                     flagged_operator_months=0)
    alerts = found["alerts"]
    charts = {metric: found["charts"].get(metric, {**EMPTY_CHART, "periods_required": MIN_CHART_PERIODS})
              for metric in METRICS if metric in ("pregnancy_rate", "avg_cl_measure", "avg_embryo_grade")}
    for metric, chart in charts.items():
        chart["alerts"] = [a for a in alerts if a["entity_type"] == "programme" and a["metric"] == metric]
        chart.pop("out", None)
    assessed = found["assessed"]
    stopped = found["status"] == "stopped"
    summary = {
        "status": found["status"], "reason": found["reason"],
        "observations": found["observations"], "observations_required": found["observations_required"],
        "total_records": len(df), "total_batches": assessed,
        "anomalous_batches": found["flagged_operator_months"],
        # Nothing was assessed when the run stopped, so there is no rate; 0.0 would read as "no anomalies".
        "anomaly_rate": None if stopped or not assessed else round(found["flagged_operator_months"] / assessed, 4),
        "critical_alerts": sum(a["severity"] == "critical" for a in alerts),
        "chart_alerts": sum("control chart" in a["methods"] for a in alerts),
        "total_alerts": len(alerts),
        "technicians_analyzed": len({o.entity_id for o in observations if o.entity_type == OPERATOR}),
        "protocols_analyzed": int(df["protocol_name"].nunique()) if "protocol_name" in df.columns and len(df) else 0,
        "months_analyzed": len({o.period for o in observations}),
        "global_pregnancy_rate": _rate(df),
        "settings": settings.as_dict(), "baseline": settings.baseline_text(), "seasons": settings.seasons_text(),
        "notes": found["notes"],
    }
    if truth is not None:
        from ml.qc.synthetic import verify_detection
        summary["synthetic_detection"] = verify_detection(truth, alerts)
    result = {"alerts": alerts, "charts": charts, "too_few_cases": too_few_cases(df), "summary": summary}
    if persist:
        _save_artifacts(save_dir or ARTIFACTS_DIR, result)
    return result


def _save_artifacts(save_dir: Path, result: dict) -> None:
    save_dir.mkdir(parents=True, exist_ok=True)
    for name in ("summary", "charts", "alerts"):
        (save_dir / f"qc_{name}.json").write_text(json.dumps(result[name], indent=2, default=str), encoding="utf-8")
    logger.info("QC run saved to %s", save_dir)


def main():
    parser = argparse.ArgumentParser(description="Run quality control on the dataset's CSV")
    parser.add_argument("--csv", type=str, default=None, help="Path to ET Data CSV")
    parser.add_argument("--with-synthetic", action="store_true", help="Run the detector's self-test (FR8.9)")
    parser.add_argument("--no-save", action="store_true", help="Write no artifact")
    args = parser.parse_args()
    result = run_qc_pipeline(csv_path=Path(args.csv) if args.csv else None, with_synthetic=args.with_synthetic,
                             persist=not args.no_save)
    print(json.dumps(result["summary"], indent=2, default=str))


if __name__ == "__main__":
    main()
