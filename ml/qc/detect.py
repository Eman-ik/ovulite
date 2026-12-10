"""Quality control's three methods on the same observations (SRS FR8.2, FR8.3, FR8.8, FR8.14, FR8.15, FR8.17; Phase 7f,
DEC-144).

An observation is one subject's figure for one month: an operator's, the programme's, or a culture medium's. Each is
measured as its distance from the baseline in its own sampling errors, so a month of 12 transfers is not judged as one of
200; the baseline's own spread (never less than sampling error alone) says what distance is ordinary. Then:

* the robust z-score: one month's distance from the baseline's median;
* the control charts: EWMA for gradual drift and CUSUM for small sustained shifts, along a subject's months in order;
* the Isolation Forest: a month whose measures together are unlike ordinary months.

A finding (subject, measure, month) signalled by two of the three is Critical, by one Warning. Nothing says why: an alert
is a statistical signal about the records. A run with too few operator months stops and says so.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

import numpy as np

from ml.model_inputs import check_training_inputs

from . import config
from .config import Settings

FOREST, CHART, ROBUST_Z = "isolation_forest", "control_chart", "robust_z"
METHODS = {FOREST: "Isolation Forest", CHART: "control chart", ROBUST_Z: "robust z-score"}
OPERATOR, PROGRAMME, MEDIUM = "operator", "programme", "medium"
COMBINATION = "combination"
# metric -> (as shown, is a rate)
METRICS = {
    "pregnancy_rate": ("First-check pregnancy rate", True), "avg_cl_measure": ("Mean CL size (mm)", False),
    "avg_embryo_grade": ("Mean embryo grade", False), "opu_recovery": ("OPU recovery rate", True),
    "maturation": ("Maturation rate", True), "cleavage": ("Cleavage rate", True),
    "blastocyst": ("Blastocyst rate", True), COMBINATION: ("Its measures together", False),
}
NO_CAUSE = "A statistical signal about the records: it does not say why."
# Measured on simulated records with one known rate (200 runs each): 4 operators x 10 months of 20 transfers, and 2 x 24
# of 40. A run looks at over a hundred figures, so some lie far out by chance alone.
BY_CHANCE = ("On simulated ordinary records (40 and 48 operator months) 15% and 27% of runs raised some alert, and 6% and "
             "11% a Critical one: an alert is a reason to look, not a conclusion.")


@dataclass
class Observation:
    group: str            # observations of one group are compared with each other
    entity_type: str
    entity_id: str        # stable: a renamed operator keeps it (FR8.16)
    entity: str           # as shown
    metric: str
    period: str           # YYYY-MM
    value: float
    n: int                # what the value is out of (results, values, oocytes)
    cases: int            # records (FR8.13's minimum)
    sd: Optional[float] = None   # for a mean: the spread of single values
    # worked out by _standardise():
    centre: float = 0.0
    se: float = 1.0
    distance: float = 0.0   # from the centre, in its own sampling errors
    z: float = 0.0          # from the baseline's median, in the baseline's robust spreads
    low: float = 0.0
    high: float = 0.0
    median: float = 0.0   # the baseline's, and its robust spread
    scale: float = 1.0
    season: Optional[str] = None
    season_adjusted: bool = False


def _mean(observations: list[Observation]) -> Optional[float]:
    n = sum(o.n for o in observations)
    return sum(o.value * o.n for o in observations) / n if n else None


def _standardise(rows: list[Observation], settings: Settings) -> Optional[str]:
    """One group's observations of one metric, measured against their baseline. Returns why they cannot be, or None."""
    is_rate = METRICS[rows[0].metric][1]
    base = [o for o in rows if settings.in_baseline(o.period)]
    if len(base) < config.MIN_BASELINE:
        return (f"the baseline ({settings.baseline_text()}) holds {len(base)} of its months, {config.MIN_BASELINE} are "
                "needed")
    overall = _mean(base)
    by_season = {}
    for name, _, _ in settings.seasons:
        part = [o for o in base if settings.season(o.period)[0] == name]
        if len({settings.season(o.period)[1] for o in part}) >= config.SEASON_MIN_YEARS:
            by_season[name] = _mean(part)
    for o in rows:
        o.season = settings.season(o.period)[0]
        o.season_adjusted = o.season in by_season
        o.centre = by_season.get(o.season, overall)
        spread = math.sqrt(max(0.0, o.centre * (1 - o.centre))) if is_rate else (o.sd or 0.0)
        if spread <= 0:
            return "it does not vary in the records"
        o.se = spread / math.sqrt(o.n)
        o.distance = (o.value - o.centre) / o.se
    ordinary = np.array([o.distance for o in base])
    median = float(np.median(ordinary))
    scale = max(1.0, 1.4826 * float(np.median(np.abs(ordinary - median))))
    reach = config.ROBUST_Z_THRESHOLD * scale
    for o in rows:
        o.median, o.scale = median, scale
        o.z = (o.distance - median) / scale
        o.low, o.high = o.centre + (median - reach) * o.se, o.centre + (median + reach) * o.se
        o.low = max(0.0, o.low)
        o.high = min(1.0, o.high) if is_rate else o.high
    return None


def smallest_empty_month(rows: list[Observation]) -> Optional[int]:
    """From how many results a month with no pregnancy at all lies outside the expected range: how much these records
    can show. None when no size would (or the rate is not assessed)."""
    if not rows or rows[0].centre <= 0 or rows[0].centre >= 1:
        return None
    o = rows[0]
    reach = (config.ROBUST_Z_THRESHOLD * o.scale - o.median) / math.sqrt(o.centre / (1 - o.centre))
    return math.ceil(reach ** 2) if reach > 0 else None


# ── Control charts ───────────────────────────────────────────────────────────────────────────────────────────────────

def control_chart(series: list[Observation], settings: Settings) -> dict:
    """EWMA and CUSUM along one subject's months, in its own sampling errors (so a small month counts as one), its target
    and spread from its baseline months. The figures are given back in the metric's unit."""
    series = sorted(series, key=lambda o: o.period)
    base = [o for o in series if settings.in_baseline(o.period)]
    out = {"periods": [o.period for o in series], "status": "ok", "periods_available": len(base),
           "periods_required": config.MIN_CHART_PERIODS, "ewma": [], "cusum": [], "out": {}}
    if len(base) < config.MIN_CHART_PERIODS:
        out["status"] = "insufficient_history"
        return out
    ordinary = np.array([o.distance for o in base])
    target = float(np.mean(ordinary))
    # The moving range: a shift inside the baseline does not widen its own limits as a standard deviation would.
    sigma = max(1.0, float(np.mean(np.abs(np.diff(ordinary)))) / 1.128)
    unit = float(np.mean([o.se for o in series]))
    middle = _mean(base)
    lam, width = config.EWMA_LAMBDA, config.EWMA_SIGMA_MULTIPLIER
    ewma, up, down = target, 0.0, 0.0
    for i, o in enumerate(series):
        ewma = lam * o.distance + (1 - lam) * ewma
        limit = width * sigma * math.sqrt(lam / (2 - lam) * (1 - (1 - lam) ** (2 * (i + 1))))
        up = max(0.0, up + (o.distance - target) / sigma - config.CUSUM_ALLOWANCE)
        down = max(0.0, down - (o.distance - target) / sigma - config.CUSUM_ALLOWANCE)
        beyond = "up" if ewma - target > limit else "down" if target - ewma > limit else None
        shift = "up" if up > config.CUSUM_THRESHOLD else "down" if down > config.CUSUM_THRESHOLD else None
        shown = middle + (ewma - target) * unit
        out["ewma"].append({"value": o.value, "ewma": shown, "target": middle, "ucl": middle + limit * unit,
                            "lcl": middle - limit * unit, "out_of_control": beyond is not None})
        out["cusum"].append({"value": o.value, "cusum_pos": up, "cusum_neg": down,
                             "threshold_pos": config.CUSUM_THRESHOLD, "threshold_neg": config.CUSUM_THRESHOLD,
                             "shift_detected": shift is not None, "shift_direction": shift or "none"})
        if beyond or shift:
            parts = []
            if beyond:
                side = f"above {show(o.metric, middle + limit * unit)}" if beyond == "up" else \
                    f"below {show(o.metric, middle - limit * unit)}"
                parts.append(f"EWMA {show(o.metric, shown)}, {side}")
            if shift:
                parts.append(f"CUSUM {max(up, down):.1f} over {config.CUSUM_THRESHOLD:g} ({shift}ward)")
            out["out"][o.period] = {"direction": beyond or shift, "detail": "; ".join(parts)}
    return out


def _excursions(chart: dict) -> dict[str, tuple[str, str]]:
    """Each out-of-control month -> the first and last month of its excursion: months in a row, the same way. One
    excursion is one issue, raised once at its first month (FR8.14)."""
    runs, current = {}, []
    for period in chart["periods"] + [None]:
        here = chart["out"].get(period) if period else None
        if current and (here is None or here["direction"] != chart["out"][current[-1]]["direction"]):
            for p in current:
                runs[p] = (current[0], current[-1])
            current = []
        if here is not None:
            current.append(period)
    return runs


# ── The Isolation Forest ─────────────────────────────────────────────────────────────────────────────────────────────

def forest_inputs(z: np.ndarray) -> np.ndarray:
    """Each measure's distance, the largest, and all together (the last two: a forest splits on one input at a time)."""
    return np.column_stack([z, np.abs(z).max(axis=1), np.sqrt((z ** 2).sum(axis=1))])


@lru_cache(maxsize=8)
def _forest(measures: int) -> tuple:
    """The forest of ordinary months for this many measures, its line, and the total ordinary months stay under."""
    from sklearn.ensemble import IsolationForest

    ordinary = forest_inputs(np.random.default_rng(config.SEED).standard_normal((config.IFOREST_REFERENCE, measures)))
    model = IsolationForest(n_estimators=config.IFOREST_N_ESTIMATORS, max_samples=config.IFOREST_MAX_SAMPLES,
                            contamination="auto", random_state=config.SEED, n_jobs=1).fit(ordinary)
    others = forest_inputs(np.random.default_rng(config.SEED + 1).standard_normal((20000, measures)))
    line = float(np.quantile(model.score_samples(others), config.IFOREST_CONTAMINATION))
    return model, line, float(np.quantile(others[:, -1], 1 - config.IFOREST_CONTAMINATION))


# ── The run ──────────────────────────────────────────────────────────────────────────────────────────────────────────

@dataclass
class _Finding:
    observation: Observation
    signals: dict = field(default_factory=dict)   # method -> what it saw
    continues_to: Optional[str] = None
    combined: Optional[tuple] = None              # (total, usual) when no measure leads


def detect(observations: list[Observation], settings: Settings, *, confound: Optional[dict] = None,
           worked: Optional[set] = None) -> dict:
    """The run. `confound`: group -> {"v", "strong", "text"}, measured before any operator-level alert is raised
    (FR8.17). `worked`: every operator's month with at least one record, (group, entity id, period), which counts
    towards the minimum (FR8.8, DEC-177) beside the months judged. Returns status, reason, how many operator months
    count and how many were judged, what each method could do, the programme's charts and the alerts (none when the
    run stops)."""
    groups: dict[tuple[str, str], list[Observation]] = defaultdict(list)
    for o in observations:
        groups[(o.group, o.metric)].append(o)
    notes, usable = [], []
    for (group, metric), rows in sorted(groups.items()):
        why = _standardise(rows, settings)
        if why is None:
            usable += rows
        else:
            notes.append(f"{METRICS[metric][0]} ({group}) is not assessed: {why}.")
    empty = smallest_empty_month([o for o in usable if o.entity_type == OPERATOR and o.metric == "pregnancy_rate"])
    if empty:
        notes.append(f"With these records' spread, an operator's month with no pregnancy at all lies outside the expected "
                     f"range from {empty} results; a smaller month cannot be told from an ordinary one by its rate alone.")
    charts = {}
    for o in usable:
        if o.entity_type == PROGRAMME and o.metric not in charts:
            charts[o.metric] = control_chart([p for p in usable if p.entity_type == PROGRAMME and p.metric == o.metric],
                                             settings)
    operator_months = {(o.group, o.entity_id, o.period) for o in observations if o.entity_type == OPERATOR}
    counted = operator_months | set(worked or ())
    result = {"status": "complete", "reason": None, "observations": len(counted), "assessed": len(operator_months),
              "observations_required": config.MIN_OBSERVATIONS, "notes": notes, "charts": charts, "alerts": [],
              "flagged_operator_months": 0}
    if len(counted) < config.MIN_OBSERVATIONS:
        result["status"] = "stopped"
        result["reason"] = (
            f"Too little data: {len(counted)} operator month{'' if len(counted) == 1 else 's'} (one operator in one "
            f"month, with at least one record); {config.MIN_OBSERVATIONS} are needed before the methods can tell an "
            "unusual month from an ordinary one. No alert is raised.")
        return result
    if len(operator_months) < len(counted):
        notes.append(f"{len(counted) - len(operator_months)} of the {len(counted)} operator months have fewer than "
                     f"{config.MIN_GROUP_CASES} cases: they count towards the run, and are listed as too few cases, "
                     "never judged.")

    notes.append(BY_CHANCE)
    findings: dict[tuple, _Finding] = {}

    def finding(o: Observation, metric: Optional[str] = None) -> _Finding:
        key = (o.entity_type, o.entity_id, metric or o.metric, o.period)
        return findings.setdefault(key, _Finding(o))

    for o in usable:                                                       # the robust z-score
        if abs(o.z) > config.ROBUST_Z_THRESHOLD:
            finding(o).signals[ROBUST_Z] = f"z {o.z:+.1f} (limit ±{config.ROBUST_Z_THRESHOLD:g})"

    series = defaultdict(list)                                             # the control charts
    for o in usable:
        series[(o.group, o.entity_type, o.entity_id, o.metric)].append(o)
    first_only = {}
    for key, rows in series.items():
        chart = control_chart(rows, settings)
        runs = _excursions(chart)
        for o in rows:
            if o.period in chart["out"]:
                f = finding(o)
                f.signals[CHART] = chart["out"][o.period]["detail"]
                start, end = runs[o.period]
                f.continues_to = end if o.period == start and end != start else None
                first_only[(o.entity_type, o.entity_id, o.metric, o.period)] = o.period == start

    for group in sorted({o.group for o in usable}):                        # the Isolation Forest
        rows = [o for o in usable if o.group == group]
        metrics = sorted({o.metric for o in rows})
        months = defaultdict(dict)
        for o in rows:
            months[(o.entity_type, o.entity_id, o.period)][o.metric] = o
        if len(metrics) < 2:
            notes.append(f"The Isolation Forest needs two measures; {group} has {len(metrics)}.")
            continue
        check_training_inputs("qc_isolation_forest", [f"z_{m}" for m in metrics] + ["largest_distance", "total_distance"])  # AIG-10
        z = np.array([[by[m].z if m in by else 0.0 for m in metrics] for by in months.values()])
        model, line, usual = _forest(len(metrics))
        scores = model.score_samples(forest_inputs(z))
        for by, values, score in zip(months.values(), z, scores):
            if score >= line:
                continue
            lead = max(by.values(), key=lambda o: abs(o.z))
            detail = (f"unlike ordinary months on {len(by)} measures together (score {-score:.2f}, line {-line:.2f}; at "
                      f"most {config.IFOREST_CONTAMINATION:.1%} of ordinary months pass it)")
            if abs(lead.z) >= 2:
                finding(lead).signals[FOREST] = detail
            else:
                f = finding(lead, COMBINATION)
                f.combined = (float(np.sqrt((values ** 2).sum())), usual)
                f.signals[FOREST] = detail

    alerts = []
    for key, f in findings.items():
        if set(f.signals) == {CHART} and not first_only.get(key, True):
            continue  # the same excursion, already raised at its first month (FR8.14)
        alerts.append(_alert(key, f, settings, (confound or {}).get(f.observation.group)))
    alerts.sort(key=lambda a: (a["severity"] != "critical", a["period"], a["entity_type"], a["entity"], a["metric"]))
    result["alerts"] = alerts
    result["flagged_operator_months"] = len({(a["entity_id"], a["period"]) for a in alerts if a["entity_type"] == OPERATOR})
    return result


def show(metric: str, value: Optional[float]) -> str:
    if value is None:
        return "—"
    return f"{value:.1%}" if METRICS[metric][1] else f"{value:.2f}"


def _alert(key: tuple, f: _Finding, settings: Settings, confound: Optional[dict]) -> dict:
    entity_type, entity_id, metric, period = key
    o = f.observation
    methods = [m for m in METHODS if m in f.signals]
    label = METRICS[metric][0]
    value, low, high = (o.value, o.low, o.high) if metric != COMBINATION else (f.combined[0], 0.0, f.combined[1])
    where = "below" if value < low else "above" if value > high else None
    who = o.entity if entity_type != PROGRAMME else "The programme"
    until = f" to {f.continues_to}" if f.continues_to else ""
    text = f"{who}, {period}{until}: {label} {show(metric, value)}" + (f" ({o.n} cases)" if metric != COMBINATION else "")
    if where:
        text += f" is {where} the expected range {show(metric, low)} to {show(metric, high)}."
    elif metric == COMBINATION:
        text += f": no single measure leads, together they are above the {high:.2f} ordinary months stay under."
    else:
        text += (f" is inside one month's expected range ({show(metric, low)} to {show(metric, high)}); "
                 + ("its months together show a sustained shift." if CHART in methods
                    else "with its other measures it is unlike ordinary months."))
    cautions = []
    if entity_type == OPERATOR:
        text += " Worth reviewing."
        cautions.append(confound["text"] if confound else
                        "Whether operators worked in different months could not be measured: the difference may reflect "
                        "timing or case mix rather than the operator.")
    if o.season and not o.season_adjusted:
        cautions.append(f"This month is in the known season \"{o.season}\", and the baseline does not hold that season in "
                        f"{config.SEASON_MIN_YEARS} years yet, so it is compared with every month: it may be the season.")
    elif o.season:
        cautions.append(f"Compared with the baseline's own \"{o.season}\" months.")
    return {
        "alert_type": "+".join(methods), "entity_type": entity_type, "entity_id": entity_id, "entity": who,
        "severity": "critical" if len(methods) >= config.CRITICAL_METHODS else "warning",
        "metric": metric, "metric_label": label, "metric_value": round(float(value), 4),
        "baseline_value": round(float(o.centre), 4) if metric != COMBINATION else None,
        "expected_low": round(float(low), 4), "expected_high": round(float(high), 4), "is_rate": METRICS[metric][1],
        "cases": o.n, "period": period, "continues_to": f.continues_to,
        "methods": [METHODS[m] for m in methods],
        "signals": [f"{METHODS[m]}: {f.signals[m]}" for m in methods],
        "cautions": cautions,
        "description": f"{text} Signalled by {len(methods)} of 3 methods. {NO_CAUSE}",
    }
