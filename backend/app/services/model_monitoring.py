"""How the pregnancy model does on the cases it was used for (SRS FR2.46, FR5.21; Phase 4b).

Computed on every request from the predictions that count in monitoring (FR5.21: the one marked used before its
transfer, not retrospective) and have a resolved outcome (Pregnant or Open), so a corrected outcome is in it at once:
a corrected first check reaches its predictions through `corrections.follow_outcome()` (FR2.46). Nothing is stored or
estimated. This is the whole period, or the last `days` days by the transfer's date; `drift()` below compares the last
30 days' outcomes with the 180 before them (FR5.14's windows) for quality control (FR8.11).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.models.et_transfer import ETTransfer
from app.models.prediction import Prediction

MIN_FOR_AUC = 10  # fewer resolved cases than this, or one outcome only: no ROC-AUC is given


def _auc(scores: list[tuple[float, int]]) -> Optional[float]:
    """ROC-AUC as the chance a pregnant case scored above an open one (ties count half). None with one class."""
    positives = [s for s, y in scores if y == 1]
    negatives = [s for s, y in scores if y == 0]
    if not positives or not negatives:
        return None
    wins = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in positives for n in negatives)
    return wins / (len(positives) * len(negatives))


def summary(db: Session, organization_id: int, days: Optional[int] = None) -> dict:
    query = (db.query(Prediction, ETTransfer.et_date)
             .join(ETTransfer, ETTransfer.transfer_id == Prediction.transfer_id)
             .filter(Prediction.organization_id == organization_id, ETTransfer.organization_id == organization_id,
                     Prediction.selected_for_case.is_(True), Prediction.is_retrospective.is_(False)))
    if days is not None:
        query = query.filter(ETTransfer.et_date >= date.today() - timedelta(days=days))
    used = [p for p, _ in query.all() if p.counts_in_monitoring]
    resolved = [(float(p.probability), 1 if p.actual_outcome == "Pregnant" else 0)
                for p in used if p.actual_outcome in ("Pregnant", "Open")]
    n = len(resolved)
    result = {"predictions_used": len(used), "resolved": n, "awaiting_outcome": len(used) - n,
              "pregnant": sum(y for _, y in resolved), "mean_predicted": None, "observed_rate": None,
              "brier_score": None, "roc_auc": None, "days": days,
              "note": "From the predictions marked used before their transfer, with the outcome as now recorded."}
    if n:
        result["mean_predicted"] = round(sum(p for p, _ in resolved) / n, 4)
        result["observed_rate"] = round(result["pregnant"] / n, 4)
        result["brier_score"] = round(sum((p - y) ** 2 for p, y in resolved) / n, 4)
    auc = _auc(resolved) if n >= MIN_FOR_AUC else None
    result["roc_auc"] = round(auc, 4) if auc is not None else None
    if n and result["roc_auc"] is None:
        result["note"] += f" No ROC-AUC under {MIN_FOR_AUC} resolved cases or with one outcome only."
    return result


# ── Drift, as a quality-control finding (SRS FR8.11, FR5.14's windows; Phase 7f, DEC-144) ────────────────────────────

RECENT_DAYS, BASELINE_DAYS = 30, 180   # FR5.14, Appendix F
MIN_OUTCOMES = 20                      # in each window; below it, no figure is compared
BRIER_DRIFT, AUC_DRIFT = 0.05, 0.05    # FR5.15 (proposed)


def _resolved(db: Session, organization_id: int) -> list[tuple]:
    """(model, the day its outcome was recorded, estimate, outcome) of every prediction that counts. By the day the
    outcome arrived: a transfer of the last 30 days has none yet, so windows by transfer date would always be empty."""
    rows = (db.query(Prediction)
            .filter(Prediction.organization_id == organization_id, Prediction.selected_for_case.is_(True),
                    Prediction.is_retrospective.is_(False), Prediction.actual_outcome_recorded_at.isnot(None)).all())
    return [(f"{p.model_name} {p.model_version}", p.actual_outcome_recorded_at.date(), float(p.probability),
             1 if p.actual_outcome == "Pregnant" else 0)
            for p in rows if p.counts_in_monitoring and p.actual_outcome in ("Pregnant", "Open")]


def _interval(recent: list[float], earlier: list[float]) -> float:
    """Half the 95% interval of the difference between two means."""
    def variance(values):
        mean = sum(values) / len(values)
        return sum((v - mean) ** 2 for v in values) / (len(values) - 1) / len(values)
    return 1.96 * (variance(recent) + variance(earlier)) ** 0.5


def drift(db: Session, organization_id: int, today: Optional[date] = None) -> dict:
    """The last 30 days' outcomes against the 180 before them, per model: a finding when the Brier score rose or the
    ROC-AUC fell by the threshold. With fewer than 20 outcomes in either window it says so and compares nothing."""
    today = today or date.today()
    start, earliest = today - timedelta(days=RECENT_DAYS), today - timedelta(days=RECENT_DAYS + BASELINE_DAYS)
    rows = _resolved(db, organization_id)
    findings, notes = [], []
    for model in sorted({r[0] for r in rows}):
        recent = [(p, y) for m, d, p, y in rows if m == model and start < d <= today]
        earlier = [(p, y) for m, d, p, y in rows if m == model and earliest < d <= start]
        if len(recent) < MIN_OUTCOMES or len(earlier) < MIN_OUTCOMES:
            notes.append(f"{model}: {len(recent)} outcomes in the last {RECENT_DAYS} days and {len(earlier)} in the "
                         f"{BASELINE_DAYS} before; {MIN_OUTCOMES} in each are needed.")
            continue
        now, then = [(p - y) ** 2 for p, y in recent], [(p - y) ** 2 for p, y in earlier]
        brier = (sum(now) / len(now), sum(then) / len(then))
        auc = (_auc(recent), _auc(earlier))
        counts = f"{len(recent)} outcomes against {len(earlier)}"
        notes.append(f"{model}: compared, {counts}.")
        checks = [("brier_score", "Brier score", brier, brier[0] - brier[1] >= BRIER_DRIFT, brier[1] + BRIER_DRIFT, "above")]
        if None not in auc:
            checks.append(("roc_auc", "ROC-AUC", auc, auc[1] - auc[0] >= AUC_DRIFT, auc[1] - AUC_DRIFT, "below"))
        half = _interval(now, then)
        for metric, label, (value, base), raised, limit, side in checks:
            if not raised:
                continue
            caution = (f"The Brier score's change is {brier[0] - brier[1]:+.3f}, 95% interval {brier[0] - brier[1] - half:+.3f} "
                       f"to {brier[0] - brier[1] + half:+.3f}: "
                       + ("more than chance." if abs(brier[0] - brier[1]) > half else "it may be chance."))
            findings.append({
                "alert_type": "model_drift", "entity_type": "prediction_model", "entity_id": model, "entity": model,
                "severity": "warning", "metric": metric, "metric_label": label, "metric_value": round(value, 4),
                "baseline_value": round(base, 4), "is_rate": False, "cases": len(recent),
                "expected_low": None if side == "above" else round(limit, 4),
                "expected_high": round(limit, 4) if side == "above" else None,
                "period": today.strftime("%Y-%m"), "continues_to": None, "methods": ["model monitoring"],
                "signals": [f"model monitoring: {label} {value:.3f}, {base:.3f} in the baseline ({counts})"],
                "cautions": [caution],
                "description": f"The pregnancy estimate ({model}), {today:%Y-%m}: {label} {value:.3f} over the last "
                               f"{RECENT_DAYS} days' outcomes is {side} the {limit:.3f} its baseline of {BASELINE_DAYS} days "
                               f"allows ({base:.3f}). A statistical signal about the estimates: it does not say why.",
            })
    if not rows:
        notes.append("No prediction that counts has an outcome yet, so the model's performance cannot be followed.")
    return {"findings": findings, "note": " ".join(notes)}
