"""How the pregnancy model does on the cases it was used for (SRS FR2.46, FR5.21; Phase 4b).

Computed on every request from the predictions that count in monitoring (FR5.21: the one marked used before its
transfer, not retrospective) and have a resolved outcome (Pregnant or Open), so a corrected outcome is in it at once:
a corrected first check reaches its predictions through `corrections.follow_outcome()` (FR2.46). Nothing is stored or
estimated. The rolling window against a baseline that FR5.14 describes is not built: this is the whole period, or the
last `days` days by the transfer's date.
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
