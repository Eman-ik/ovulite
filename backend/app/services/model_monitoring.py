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


# ── Monitoring windows and the inputs' distribution (SRS FR5.14, FR5.15; Phase 7g, DEC-145) ──────────────────────────

SHIFT_LEVEL = 0.05        # FR5.15 (proposed); divided by the inputs tested, so ten inputs are not ten chances
MIN_NEW_OUTCOMES = 20     # FR5.15: since the last request
CALIBRATION_GROUPS = 5
NUMERIC_INPUTS = ("cl_measure_mm", "embryo_stage", "embryo_grade", "heat_day", "bc_score", "days_opu_to_et",
                  "donor_bw_epd", "sire_bw_epd")


def _average_precision(scores: list[tuple[float, int]]) -> Optional[float]:
    """PR-AUC as average precision; estimates that tie are taken together. None without a pregnant case."""
    positives = sum(y for _, y in scores)
    if not positives:
        return None
    total, tp, seen, recall = 0.0, 0, 0, 0.0
    ordered = sorted(scores, key=lambda s: -s[0])
    i = 0
    while i < len(ordered):
        j = i
        while j < len(ordered) and ordered[j][0] == ordered[i][0]:
            tp += ordered[j][1]
            seen += 1
            j += 1
        new_recall = tp / positives
        total += (new_recall - recall) * tp / seen
        recall, i = new_recall, j
    return total


def _calibration(scores: list[tuple[float, int]]) -> dict:
    """The observed rate against the mean estimate, with the 95% interval of the difference, and by group of estimates."""
    from app.services.comparisons import wilson

    n = len(scores)
    gaps = [y - p for p, y in scores]
    gap = sum(gaps) / n
    half = 1.96 * (sum((g - gap) ** 2 for g in gaps) / (n - 1) / n) ** 0.5 if n > 1 else 0.0
    ordered = sorted(scores)
    groups = []
    for g in range(CALIBRATION_GROUPS):
        part = ordered[n * g // CALIBRATION_GROUPS: n * (g + 1) // CALIBRATION_GROUPS]
        if part:
            k = sum(y for _, y in part)
            low, high = wilson(k, len(part))
            groups.append({"n": len(part), "mean_estimate": round(sum(p for p, _ in part) / len(part), 4),
                           "observed": round(k / len(part), 4), "low": round(low, 4), "high": round(high, 4)})
    return {"difference": round(gap, 4), "low": round(gap - half, 4), "high": round(gap + half, 4),
            "clear": abs(gap) > half, "groups": groups}


def _figures(scores: list[tuple[float, int]], days: str) -> dict:
    """One window's figures; with too few outcomes, only how many there are (never a figure)."""
    n = len(scores)
    out = {"outcomes": n, "pregnant": sum(y for _, y in scores), "required": MIN_OUTCOMES, "days": days, "reason": None,
           "mean_estimate": None, "observed_rate": None, "brier_score": None, "roc_auc": None, "pr_auc": None,
           "calibration": None}
    if n < MIN_OUTCOMES:
        out["reason"] = f"Not yet enough outcomes: {n} of {MIN_OUTCOMES} needed."
        return out
    auc, ap = _auc(scores), _average_precision(scores)
    out.update(mean_estimate=round(sum(p for p, _ in scores) / n, 4), observed_rate=round(out["pregnant"] / n, 4),
               brier_score=round(sum((p - y) ** 2 for p, y in scores) / n, 4),
               roc_auc=None if auc is None else round(auc, 4), pr_auc=None if ap is None else round(ap, 4),
               calibration=_calibration(scores))
    return out


def windows(db: Session, organization_id: int, today: Optional[date] = None) -> list[dict]:
    """FR5.14: per model, the last 30 days' outcomes beside the 180 before, always with their number."""
    today = today or date.today()
    start, earliest = today - timedelta(days=RECENT_DAYS), today - timedelta(days=RECENT_DAYS + BASELINE_DAYS)
    rows = _resolved(db, organization_id)
    out = []
    for model in sorted({r[0] for r in rows}):
        mine = [(d, p, y) for m, d, p, y in rows if m == model]
        out.append({"model": model, "outcomes": len(mine),
                    "recent": _figures([(p, y) for d, p, y in mine if start < d <= today], f"last {RECENT_DAYS} days"),
                    "baseline": _figures([(p, y) for d, p, y in mine if earliest < d <= start],
                                         f"the {BASELINE_DAYS} days before"),
                    "note": "By the day each outcome was recorded; only the estimates marked used before their transfer count "
                            "(FR5.21)."})
    return out


def ks_two_sample(left: list[float], right: list[float]) -> tuple[float, float]:
    """The Kolmogorov-Smirnov distance between two samples and its p-value (the asymptotic form; with ties, as the whole
    numbers here have, it errs towards no difference)."""
    import numpy as np

    a, b = np.sort(np.asarray(left, float)), np.sort(np.asarray(right, float))
    both = np.concatenate([a, b])
    d = float(np.max(np.abs(np.searchsorted(a, both, side="right") / len(a) - np.searchsorted(b, both, side="right") / len(b))))
    en = (len(a) * len(b) / (len(a) + len(b))) ** 0.5
    lam = (en + 0.12 + 0.11 / en) * d
    if lam < 0.2:
        return d, 1.0
    p = 2 * sum((-1) ** (j - 1) * np.exp(-2 * j * j * lam * lam) for j in range(1, 101))
    return d, float(min(1.0, max(0.0, p)))


def input_shift(db: Session, organization_id: int, today: Optional[date] = None) -> dict:
    """FR5.15: whether the inputs of the estimates that count changed: the last 30 days against the 180 before, per
    numeric input with 20 values in each, at 5% divided by the inputs tested."""
    today = today or date.today()
    start, earliest = today - timedelta(days=RECENT_DAYS), today - timedelta(days=RECENT_DAYS + BASELINE_DAYS)
    rows = [p for p in db.query(Prediction).filter(
        Prediction.organization_id == organization_id, Prediction.selected_for_case.is_(True),
        Prediction.is_retrospective.is_(False)).all() if p.counts_in_monitoring and p.predicted_at is not None]
    tested = []
    for name in NUMERIC_INPUTS:
        values = [(p.predicted_at.date(), (p.feature_snapshot or {}).get(name)) for p in rows]
        values = [(d, float(v)) for d, v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
        recent = [v for d, v in values if start < d <= today]
        earlier = [v for d, v in values if earliest < d <= start]
        if len(recent) >= MIN_OUTCOMES and len(earlier) >= MIN_OUTCOMES:
            d, p = ks_two_sample(recent, earlier)
            tested.append({"input": name, "distance": round(d, 4), "p_value": round(p, 5), "recent": len(recent),
                           "baseline": len(earlier)})
    level = SHIFT_LEVEL / len(tested) if tested else None
    return {"tested": tested, "level": None if level is None else round(level, 5),
            "shifted": [t for t in tested if t["p_value"] < level] if tested else [],
            "note": "" if tested else f"No input has {MIN_OUTCOMES} values in both windows yet."}
