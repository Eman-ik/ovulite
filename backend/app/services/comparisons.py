"""Fair comparisons of protocols, technicians and periods (SRS FR7.13 to FR7.15, FR7.17, FR7.27; Phase 7e, DEC-143).

Every comparison here says what it can and cannot support. A step whose data are too thin says so and gives no number.

* FR7.14, the protocol ladder: (1) raw rates with 95% Wilson intervals; (2) how closely protocol and period go together
  (Cramer's V); (3) inverse-probability-weighted rates; (4) doubly robust (AIPW) rates; (5) the factors of the outcome
  model. Intervals of (3) and (4) come from each estimator's influence function, so the same records give the same
  answer. A conclusion that changes after adjustment is named.
* FR7.15, technician x protocol: only where at least two technicians each have two of the same protocols with the minimum
  number of results; otherwise the interaction "cannot be estimated".
* FR7.27, fair use of staff data: a technician's result is compared with what their own cases predict, by a model fitted
  on the other technicians' cases (protocol, fresh or frozen, recipient factors). Under the minimum number of results a
  technician is not shown. The words are "worth reviewing", never better or worse.

The models are ridge logistic regressions in numpy (a small penalty keeps a thin column from exploding); the intervals are
asymptotic. They describe association in observational records, not the effect of a protocol or of a person.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Optional

import numpy as np
from sqlalchemy.orm import Session, joinedload

from app.services.pregnancy_results import normalize_pregnancy_result

TECHNICIAN_MIN_RESULTS = 20  # Appendix F: a technician with fewer results is not shown (FR7.27)
PROTOCOL_MIN_RESULTS = 20
STRONG_ASSOCIATION = 0.3  # Cramer's V from which protocol and period (or operator and period) are too entangled (proposed)
MIN_EVENTS = 5           # pregnancies, and not-pregnancies, a group needs before a model speaks about it
PROPENSITY_FLOOR = 0.05  # a case with a smaller chance than this of receiving the protocol tells little about it
MAX_UNLIKELY = 0.05      # above this share of such cases the protocol is not estimated (chosen by simulation, DEC-143)
Z = 1.959964


@dataclass
class Case:
    pregnant: int
    protocol: Optional[str]
    technician: Optional[str]
    frozen: Optional[int]
    cl: Optional[float]
    bcs: Optional[float]
    heat_day: Optional[float]
    heifer: Optional[int]
    month: str
    embryo_batch: Optional[int] = None

    @property
    def quarter(self) -> str:
        year, month = self.month.split("-")
        return f"{year}-Q{(int(month) - 1) // 3 + 1}"


def coded(kind: str, name: Optional[str], codes: bool) -> Optional[str]:
    """A name, or its stable code where the reader gets no names (the researcher, DEC-146)."""
    if not codes or name is None:
        return name
    from app.services.report_datasets import code
    return code(kind, name)


def cases(db: Session, organization_id: int, codes: bool = False) -> list[Case]:
    """Every transfer with a first-check result (Pregnant or Open), as `outcome_counts.first_check` counts them: voided,
    awaiting, recheck and lost to follow-up are left out."""
    from app.models.embryo import Embryo
    from app.models.et_transfer import ETTransfer
    from app.services import one_history

    found = []
    people = one_history.operators(db, organization_id)  # one history for a renamed operator (FR8.16)
    rows = (db.query(ETTransfer).options(joinedload(ETTransfer.protocol), joinedload(ETTransfer.technician),
                                         joinedload(ETTransfer.recipient), joinedload(ETTransfer.embryo).load_only(
                                             Embryo.embryo_id, Embryo.fresh_or_frozen, Embryo.ivf_batch_id))
            .filter(ETTransfer.organization_id == organization_id, ETTransfer.et_date.isnot(None)).all())
    for t in rows:
        result = normalize_pregnancy_result(t.pc1_result)
        if t.follow_up_lost_on is not None or result not in ("Pregnant", "Open"):
            continue
        frozen = None if t.embryo is None or t.embryo.fresh_or_frozen is None else int(t.embryo.fresh_or_frozen == "Frozen")
        kind = t.recipient.cow_or_heifer if t.recipient else None
        found.append(Case(int(result == "Pregnant"), t.protocol.name if t.protocol else None,
                          coded("staff", people[t.technician_id].name, codes) if t.technician_id in people else None, frozen,
                          None if t.cl_measure_mm is None else float(t.cl_measure_mm),
                          None if t.bc_score is None else float(t.bc_score),
                          None if t.heat_day is None else float(t.heat_day),
                          None if kind is None else int(kind == "Heifer"), t.et_date.strftime("%Y-%m"),
                          t.embryo.ivf_batch_id if t.embryo else None))
    return found


# ── Statistics ───────────────────────────────────────────────────────────────

def wilson(k: int, n: int) -> tuple[Optional[float], Optional[float]]:
    if n == 0:
        return None, None
    p, z2 = k / n, Z * Z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def pct(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(value * 100, 1)


def cramers_v(left: list, right: list) -> Optional[float]:
    """Bias-corrected Cramer's V between two categories, 0 (unrelated) to 1; None when either never varies."""
    rows, cols = sorted(set(left)), sorted(set(right))
    n = len(left)
    if len(rows) < 2 or len(cols) < 2 or n < 2:
        return None
    table = np.zeros((len(rows), len(cols)))
    for a, b in zip(left, right):
        table[rows.index(a), cols.index(b)] += 1
    expected = table.sum(1, keepdims=True) @ table.sum(0, keepdims=True) / n
    chi2 = float(((table - expected) ** 2 / expected).sum())
    r, c = len(rows), len(cols)
    phi2 = max(0.0, chi2 / n - (r - 1) * (c - 1) / (n - 1))
    r_, c_ = r - (r - 1) ** 2 / (n - 1), c - (c - 1) ** 2 / (n - 1)
    return round(math.sqrt(phi2 / max(1e-9, min(r_ - 1, c_ - 1))), 3)


def fit_logistic(x: np.ndarray, y: np.ndarray, ridge: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """Ridge logistic regression by Newton's method (the intercept, column 0, is not penalised); (beta, covariance)."""
    beta = np.zeros(x.shape[1])
    penalty = np.full(x.shape[1], ridge)
    penalty[0] = 0.0
    for _ in range(50):
        p = 1 / (1 + np.exp(-np.clip(x @ beta, -30, 30)))
        w = np.clip(p * (1 - p), 1e-6, None)
        hessian = (x * w[:, None]).T @ x + np.diag(penalty)
        step = np.linalg.solve(hessian, x.T @ (y - p) - penalty * beta)
        beta = beta + step
        if np.abs(step).max() < 1e-8:
            break
    p = 1 / (1 + np.exp(-np.clip(x @ beta, -30, 30)))
    w = np.clip(p * (1 - p), 1e-6, None)
    return beta, np.linalg.inv((x * w[:, None]).T @ x + np.diag(penalty))


def predict(x: np.ndarray, beta: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-np.clip(x @ beta, -30, 30)))


# ── The case-mix columns ─────────────────────────────────────────────────────

NUMERIC = (("cl", "CL size (mm, per 1 SD)"), ("bcs", "Body condition score (per 1 SD)"), ("heat_day", "Heat day (per 1 SD)"))


class Design:
    """The case-mix columns of a set of cases: numbers centred and scaled on these cases, a missing one set to their mean
    with a "not recorded" column beside it. `columns()` gives the same columns for other cases."""

    def __init__(self, rows: list[Case], quarters: bool):
        self.stats, self.keep = {}, []
        for key, _ in NUMERIC:
            known = [getattr(c, key) for c in rows if getattr(c, key) is not None]
            self.stats[key] = (float(np.mean(known)) if known else 0.0, float(np.std(known)) or 1.0 if known else 1.0,
                               len(known))
        self.quarters = sorted({c.quarter for c in rows})[1:] if quarters else []
        raw, labels = self._raw(rows)
        self.keep = [i for i in range(raw.shape[1]) if raw[:, i].std() > 1e-9]
        self.labels = [labels[i] for i in self.keep]

    def _raw(self, rows: list[Case]) -> tuple[np.ndarray, list[str]]:
        columns, labels = [], []
        for key, label in (("frozen", "Frozen embryo (against fresh)"), ("heifer", "Heifer (against cow)")):
            values = [getattr(c, key) for c in rows]
            columns.append([0.5 if v is None else float(v) for v in values])
            labels.append(label)
            columns.append([float(v is None) for v in values])
            labels.append(f"{label}: not recorded")
        for key, label in NUMERIC:
            mean, sd, _ = self.stats[key]
            values = [getattr(c, key) for c in rows]
            columns.append([0.0 if v is None else (v - mean) / sd for v in values])
            labels.append(label)
            columns.append([float(v is None) for v in values])
            labels.append(f"{label}: not recorded")
        for q in self.quarters:
            columns.append([float(c.quarter == q) for c in rows])
            labels.append(f"Period {q}")
        return np.array(columns, dtype=float).T if rows else np.zeros((0, len(labels))), labels

    def columns(self, rows: list[Case]) -> np.ndarray:
        return self._raw(rows)[0][:, self.keep]


def _with_intercept(x: np.ndarray) -> np.ndarray:
    return np.hstack([np.ones((x.shape[0], 1)), x])


def _dummies(values: list, levels: list) -> np.ndarray:
    return np.array([[float(v == level) for level in levels] for v in values]).reshape(len(values), len(levels))


# ── FR7.14: the protocol ladder ──────────────────────────────────────────────

def _verdict(low: float, high: float) -> str:
    return "higher" if low > 0 else "lower" if high < 0 else "no clear difference"


def protocol_ladder(rows: list[Case]) -> dict:
    rows = [c for c in rows if c.protocol]
    counts = Counter(c.protocol for c in rows)
    if not counts:
        return {"available": False, "reason": "No transfer has both a protocol and a first-check result."}
    names = [name for name, _ in counts.most_common()]
    baseline = names[0]
    v_quarter = cramers_v([c.protocol for c in rows], [c.quarter for c in rows])
    y = np.array([c.pregnant for c in rows], dtype=float)
    group = np.array([c.protocol for c in rows])
    usable = [p for p in names if counts[p] >= PROTOCOL_MIN_RESULTS
              and MIN_EVENTS <= int(y[group == p].sum()) <= counts[p] - MIN_EVENTS]
    model = _ladder_models(rows, usable) if len(usable) >= 2 and baseline in usable else None

    out = []
    for name in names:
        n, k = counts[name], int(y[group == name].sum())
        low, high = wilson(k, n)
        row = {"protocol": name, "n": n, "pregnant": k, "baseline": name == baseline, "raw_pct": pct(k / n),
               "raw_low_pct": pct(low), "raw_high_pct": pct(high), "too_few": n < PROTOCOL_MIN_RESULTS,
               "ipw": None, "aipw": None, "ipw_reason": None, "aipw_reason": None, "conclusion_raw": None,
               "conclusion_adjusted": None, "conclusion_changes": False}
        if name != baseline and n >= PROTOCOL_MIN_RESULTS:
            row["conclusion_raw"] = _verdict(*_raw_difference(k, n, int(y[group == baseline].sum()), counts[baseline]))
        reason = None
        if name not in usable:
            reason = (f"Fewer than {PROTOCOL_MIN_RESULTS} results" if n < PROTOCOL_MIN_RESULTS
                      else f"Fewer than {MIN_EVENTS} pregnancies or not-pregnancies")
        elif model is None:
            reason = "Nothing to compare it with: only one protocol has enough results"
        else:
            reason = model["overlap"].get(name)
        if reason:
            row["ipw_reason"] = row["aipw_reason"] = f"Cannot be estimated: {reason}"
        else:
            for key in ("ipw", "aipw"):
                estimate, phi = model[key][name]
                se = math.sqrt(float((phi ** 2).sum())) / len(phi)
                row[key] = {"rate_pct": pct(estimate), "low_pct": pct(max(0.0, estimate - Z * se)),
                            "high_pct": pct(min(1.0, estimate + Z * se))}
            if name != baseline and not model["overlap"].get(baseline):
                d = model["aipw"][name][0] - model["aipw"][baseline][0]
                phi = model["aipw"][name][1] - model["aipw"][baseline][1]
                se = math.sqrt(float((phi ** 2).sum())) / len(phi)
                row["conclusion_adjusted"] = _verdict(d - Z * se, d + Z * se)
                row["conclusion_changes"] = row["conclusion_adjusted"] != row["conclusion_raw"]
        out.append(row)

    changed = [r["protocol"] for r in out if r["conclusion_changes"]]
    strong = v_quarter is not None and v_quarter >= STRONG_ASSOCIATION
    return {
        "available": True, "baseline": baseline, "cases": len(rows), "rows": out,
        "confounding": {
            "cramers_v_period": v_quarter, "strong": strong,
            "note": (f"Protocol and the period of use are tied together (Cramer's V {v_quarter}): protocols were used in "
                     "different periods, so a raw difference between them may be a difference between periods."
                     if strong else "Protocols were used in overlapping periods; a raw difference is less likely to be "
                     f"only a difference between periods (Cramer's V {v_quarter}).") if v_quarter is not None
            else "The association cannot be measured: protocol or period does not vary.",
        },
        "factors": model["factors"] if model else [],
        "factors_reason": None if model else "Cannot be estimated: fewer than two protocols have enough results",
        "conclusion_changes": changed,
        "comparisons": sum(1 for r in out if r["conclusion_raw"]),
        "note": ("Each protocol is compared with the one used most, at 95%; with several comparisons about one in twenty "
                 "looks clear by chance. Weighting and the doubly robust estimate adjust for fresh or frozen, CL size, "
                 "body condition, heat day, cow or heifer and the period, as recorded. They describe association in "
                 "these records, not the effect of changing the protocol."),
    }


def _raw_difference(k1: int, n1: int, k0: int, n0: int) -> tuple[float, float]:
    p1, p0 = k1 / n1, k0 / n0
    se = math.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
    return p1 - p0 - Z * se, p1 - p0 + Z * se


def _ladder_models(rows: list[Case], usable: list[str]) -> dict:
    kept = [c for c in rows if c.protocol in usable]
    y = np.array([c.pregnant for c in kept], dtype=float)
    protocol = np.array([c.protocol for c in kept])
    design = Design(kept, quarters=True)
    mix = design.columns(kept)
    x_mix = _with_intercept(mix)
    propensity = np.column_stack([predict(x_mix, fit_logistic(x_mix, (protocol == p).astype(float))[0]) for p in usable])
    propensity = propensity / propensity.sum(1, keepdims=True)
    dummies = _dummies(list(protocol), usable[1:])
    x_out = _with_intercept(np.hstack([dummies, mix]))
    beta, cov = fit_logistic(x_out, y)
    ipw, aipw, overlap = {}, {}, {}
    for j, p in enumerate(usable):
        treated = (protocol == p).astype(float)
        e = np.clip(propensity[:, j], PROPENSITY_FLOOR, None)
        weights = treated / e
        ess = float(weights.sum() ** 2 / (weights ** 2).sum())
        n = int(treated.sum())
        unlikely = float((propensity[:, j] < PROPENSITY_FLOOR).mean())
        if ess < PROTOCOL_MIN_RESULTS or ess < 0.3 * n:
            overlap[p] = (f"the cases that received it are too unlike the others (the weighted cases are worth about "
                          f"{ess:.0f} of {n})")
        elif unlikely > MAX_UNLIKELY:
            overlap[p] = f"{unlikely * 100:.0f}% of the cases had almost no chance of receiving it, so it cannot be weighed"
        own = treated / e
        ipw_rate = float((own * y).sum() / own.sum())
        ipw_phi = own * (y - ipw_rate) / own.mean()
        counterfactual = np.hstack([np.ones((len(kept), 1)),
                                    np.repeat([[float(level == p) for level in usable[1:]]], len(kept), axis=0), mix])
        mu = predict(counterfactual, beta)
        scores = mu + own * (y - mu)
        aipw_rate = float(scores.mean())
        ipw[p] = (ipw_rate, ipw_phi)
        aipw[p] = (aipw_rate, scores - aipw_rate)
    offset = 1 + len(usable) - 1
    factors = []
    for i, label in enumerate(design.labels):
        b, se = float(beta[offset + i]), math.sqrt(float(cov[offset + i, offset + i]))
        factors.append({"factor": label, "odds_ratio": round(math.exp(b), 2), "low": round(math.exp(b - Z * se), 2),
                        "high": round(math.exp(b + Z * se), 2), "clear": abs(b) > Z * se})
    return {"ipw": ipw, "aipw": aipw, "overlap": overlap, "factors": factors}


# ── FR7.27 and FR7.15: technicians ───────────────────────────────────────────

def technicians(rows: list[Case]) -> dict:
    """Each technician's result against what their own cases predict (FR7.27). Under the minimum: not shown."""
    named = [c for c in rows if c.technician]
    counts = Counter(c.technician for c in named)
    shown = sorted(t for t, n in counts.items() if n >= TECHNICIAN_MIN_RESULTS)
    hidden = len(counts) - len(shown)
    programme = float(np.mean([c.pregnant for c in named])) if named else None
    protocols = [p for p, _ in Counter(c.protocol for c in named if c.protocol).most_common()]
    out = []
    for name in sorted(shown, key=lambda t: -counts[t]):
        mine = [c for c in named if c.technician == name]
        others = [c for c in named if c.technician != name]
        k = sum(c.pregnant for c in mine)
        low, high = wilson(k, len(mine))
        row = {"technician": name, "n": len(mine), "pregnant": k, "raw_pct": pct(k / len(mine)), "raw_low_pct": pct(low),
               "raw_high_pct": pct(high), "expected_pct": None, "difference_points": None, "difference_low": None,
               "difference_high": None, "worth_reviewing": None, "reason": None}
        reason = _support(mine, others)
        if reason:
            row["reason"] = f"Cannot be compared fairly: {reason}"
        else:
            p, model_variance = _expected(mine, others, protocols)
            # Their own chance variation, and the uncertainty of the model fitted on the others.
            spread = math.sqrt(float((p * (1 - p)).sum()) + model_variance)
            n, difference = len(mine), (k - float(p.sum())) / len(mine)
            half = Z * spread / n
            row["expected_pct"] = pct(float(p.sum()) / n)
            row["difference_points"], row["difference_low"], row["difference_high"] = (
                round(difference * 100, 1), round((difference - half) * 100, 1), round((difference + half) * 100, 1))
            row["worth_reviewing"] = ("higher than their cases predict" if difference - half > 0 else
                                      "lower than their cases predict" if difference + half < 0 else "no")
        out.append(row)
    v = cramers_v([c.technician for c in named], [c.quarter for c in named]) if named else None
    strong = v is not None and v >= STRONG_ASSOCIATION
    return {
        "minimum": TECHNICIAN_MIN_RESULTS, "programme_pct": pct(programme), "rows": out,
        "hidden_below_minimum": hidden, "period_association": v, "period_association_strong": strong,
        "caution": (f"Technicians worked in different periods (Cramer's V {v}), so part of any difference may be the period "
                    "they worked in, not the person: review the period first.") if strong else None,
        "note": ("Each technician's results beside what their own cases predict: a model of protocol, fresh or frozen, CL "
                 "size, body condition, heat day and cow or heifer, fitted on the other technicians' cases. 'Worth "
                 "reviewing' means the difference is larger than chance and case mix explain; it says nothing about why, "
                 "and never that someone worked well or badly. One technician far from the rest also moves what the "
                 "others' cases predict for everyone else."),
    }


def _support(mine: list[Case], others: list[Case]) -> Optional[str]:
    if len(others) < 100 or sum(c.pregnant for c in others) < 20:
        return f"only {len(others)} other results to learn from"
    common = Counter(c.protocol for c in others)
    known = sum(1 for c in mine if c.protocol and common[c.protocol] >= MIN_EVENTS)
    if known / len(mine) < 0.8:
        return f"{100 - round(known / len(mine) * 100)}% of their cases used a protocol the others hardly used"
    return None


def _mix_matrix(rows: list[Case], others: list[Case], protocols: list[str]) -> tuple[np.ndarray, np.ndarray]:
    design = Design(others, quarters=False)
    used = [p for p in protocols if sum(c.protocol == p for c in others) >= MIN_EVENTS][1:]

    def build(cases_: list[Case]) -> np.ndarray:
        return _with_intercept(np.hstack([_dummies([c.protocol for c in cases_], used), design.columns(cases_)]))
    return build(others), build(rows)


def _expected(mine, others, protocols):
    """(each of their cases' chance, from the others' model; the variance of its sum from the model itself)."""
    x, mine_x = _mix_matrix(mine, others, protocols)
    y = np.array([c.pregnant for c in others], dtype=float)
    beta, cov = fit_logistic(x, y)
    p = predict(mine_x, beta)
    gradient = (mine_x * (p * (1 - p))[:, None]).sum(0)
    return p, float(gradient @ cov @ gradient)


def interaction(rows: list[Case]) -> dict:
    """FR7.15: does a protocol's result depend on who does the transfer? Subject to FR7.27's minimum."""
    cells: dict[tuple[str, str], list[Case]] = defaultdict(list)
    for c in rows:
        if c.technician and c.protocol:
            cells[(c.technician, c.protocol)].append(c)
    shown = {key: group for key, group in cells.items() if len(group) >= TECHNICIAN_MIN_RESULTS}
    table = []
    for (technician, protocol), group in sorted(shown.items()):
        k = sum(c.pregnant for c in group)
        low, high = wilson(k, len(group))
        table.append({"technician": technician, "protocol": protocol, "n": len(group), "pregnant": k, "raw_pct": pct(k / len(group)),
                      "low_pct": pct(low), "high_pct": pct(high)})
    per_technician: dict[str, set] = defaultdict(set)
    for technician, protocol in shown:
        per_technician[technician].add(protocol)
    answer = {"cells": table, "hidden_below_minimum": len(cells) - len(shown), "minimum": TECHNICIAN_MIN_RESULTS,
              "available": False, "p_value": None, "note": "Raw rates of the cells with enough results; not adjusted."}
    common = None
    for a in per_technician:
        for b in per_technician:
            if a < b and len(per_technician[a] & per_technician[b]) >= 2:
                common = (a, b)
                shared = sorted(per_technician[a] & per_technician[b])
    if common is None:
        answer["reason"] = ("Cannot be estimated: no two technicians have at least two protocols in common with "
                            f"{TECHNICIAN_MIN_RESULTS} results each ({len(shown)} of {len(cells)} technician and protocol "
                            "pairs have that many).")
        return answer
    group = [c for c in rows if (c.technician, c.protocol) in shown and c.protocol in shared and c.technician in common]
    design = Design(group, quarters=False)
    base = _with_intercept(np.hstack([_dummies([c.technician for c in group], [common[1]]),
                                      _dummies([c.protocol for c in group], shared[1:]), design.columns(group)]))
    inter = np.hstack([base, np.array([[float(c.technician == common[1] and c.protocol == p) for p in shared[1:]] for c in group])])
    y = np.array([c.pregnant for c in group], dtype=float)

    def log_likelihood(x):
        beta, _ = fit_logistic(x, y, ridge=1e-6)
        p = np.clip(predict(x, beta), 1e-9, 1 - 1e-9)
        return float((y * np.log(p) + (1 - y) * np.log(1 - p)).sum())

    df = len(shared) - 1
    statistic = max(0.0, 2 * (log_likelihood(inter) - log_likelihood(base)))
    answer.update({"available": True, "technicians": list(common), "protocols": shared, "degrees_of_freedom": df,
                   "p_value": round(chi2_sf(statistic, df), 4),
                   "conclusion": ("The protocol's result depends on who did the transfer, beyond chance"
                                  if chi2_sf(statistic, df) < 0.05 else "No clear interaction: the protocol's result does not "
                                  "clearly depend on who did the transfer")})
    return answer


def chi2_sf(x: float, df: int) -> float:
    """Survival function of the chi-square distribution, by the regularised upper incomplete gamma function."""
    if x <= 0:
        return 1.0
    a, half = df / 2, x / 2
    if half < a + 1:
        term = total = 1 / a
        n = a
        while True:
            n += 1
            term *= half / n
            total += term
            if term < total * 1e-14:
                break
        return 1 - total * math.exp(-half + a * math.log(half) - math.lgamma(a))
    b = half + 1 - a
    c, d = 1e300, 1 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = 1 / (an * d + b)
        c = b + an / c
        step = d * c
        h *= step
        if abs(step - 1) < 1e-14:
            break
    return math.exp(-half + a * math.log(half) - math.lgamma(a)) * h


# ── FR7.13: rate by CL-size band, and by P4 band once it is recorded ─────────

CL_BANDS = ((0, 10, "under 10 mm"), (10, 13, "10 to 13 mm"), (13, 16, "13 to 16 mm"), (16, 19, "16 to 19 mm"), (19, 1e9, "19 mm or more"))
P4_BANDS = ((0, 1, "under 1 ng/ml"), (1, 2, "1 to 2 ng/ml"), (2, 5, "2 to 5 ng/ml"), (5, 1e9, "5 ng/ml or more"))


def band_rows(pairs: list[tuple[float, int]], bands) -> list[dict]:
    """Rate in each band [low, high) with its 95% interval; a band with nothing in it is not drawn."""
    rows = []
    for low, high, label in bands:
        group = [y for value, y in pairs if low <= value < high]
        if not group:
            continue
        k = sum(group)
        lo, hi = wilson(k, len(group))
        rows.append({"band": label, "n": len(group), "pregnant": k, "rate_pct": pct(k / len(group)), "low_pct": pct(lo),
                     "high_pct": pct(hi), "too_few": len(group) < 20})
    return rows


def p4_values(db: Session, organization_id: int) -> list[tuple[float, int]]:
    """(progesterone, pregnant) of the transfers with a result whose imported record holds a P4 value."""
    from app.models.case_metadata import CaseMetadata
    from app.models.et_transfer import ETTransfer

    values = {m.transfer_id: m.data.get("p4_ng_ml") for m in db.query(CaseMetadata).filter(
        CaseMetadata.organization_id == organization_id) if (m.data or {}).get("p4_ng_ml") is not None}
    if not values:
        return []
    pairs = []
    for t in db.query(ETTransfer).filter(ETTransfer.organization_id == organization_id,
                                         ETTransfer.transfer_id.in_(list(values))):
        result = normalize_pregnancy_result(t.pc1_result)
        if t.follow_up_lost_on is None and result in ("Pregnant", "Open"):
            pairs.append((float(values[t.transfer_id]), int(result == "Pregnant")))
    return pairs


def bands(rows: list[Case], p4: list[tuple[float, int]]) -> dict:
    cl = [(c.cl, c.pregnant) for c in rows if c.cl is not None]
    return {"cl": band_rows(cl, CL_BANDS), "cl_recorded": len(cl), "cl_missing": len(rows) - len(cl),
            "p4": band_rows(p4, P4_BANDS) if p4 else None,
            "p4_reason": None if p4 else "No progesterone (P4) value is recorded, so no P4 chart is shown (FR7.13).",
            "note": "Rates by band with their 95% intervals; the bands are proposed. A band with fewer than 20 results is marked."}


# ── FR7.17: trends by operator and by batch ──────────────────────────────────

def operator_trend(rows: list[Case]) -> dict:
    """Each technician's quarters with enough results: the quarter's rate against what its own cases predict (FR7.27)."""
    named = [c for c in rows if c.technician]
    quarters: dict[tuple[str, str], list[Case]] = defaultdict(list)
    for c in named:
        quarters[(c.technician, c.quarter)].append(c)
    rows_out, hidden = [], 0
    for (name, quarter), group in sorted(quarters.items()):
        if len(group) < TECHNICIAN_MIN_RESULTS:
            hidden += 1
            continue
        k = sum(c.pregnant for c in group)
        low, high = wilson(k, len(group))
        rows_out.append({"technician": name, "quarter": quarter, "n": len(group), "pregnant": k, "raw_pct": pct(k / len(group)),
                         "low_pct": pct(low), "high_pct": pct(high)})
    return {"rows": rows_out, "hidden_below_minimum": hidden, "minimum": TECHNICIAN_MIN_RESULTS,
            "note": "Raw rates by quarter with their intervals; not adjusted for case mix, so a change may be a change of "
                    "cases. Quarters with fewer results than the minimum are not shown."}


def batch_trend(batches: list, window: int = 10) -> dict:
    """Blastocysts per cleaved embryo of each IVF batch, in date order, with the pooled rate of the last `window`."""
    known = [b for b in sorted(batches, key=lambda b: (b.ivf_date is None, b.ivf_date, b.ivf_batch_id))
             if b.cleaved_embryos and b.blastocysts is not None and b.ivf_date is not None and b.blastocysts <= b.cleaved_embryos]
    rows = []
    for i, b in enumerate(known):
        low, high = wilson(b.blastocysts, b.cleaved_embryos)
        tail = known[max(0, i - window + 1):i + 1]
        rows.append({"ivf_batch_id": b.ivf_batch_id, "ivf_date": b.ivf_date, "cleaved": b.cleaved_embryos,
                     "blastocysts": b.blastocysts, "rate_pct": pct(b.blastocysts / b.cleaved_embryos),
                     "low_pct": pct(low), "high_pct": pct(high),
                     "rolling_pct": pct(sum(x.blastocysts for x in tail) / sum(x.cleaved_embryos for x in tail))})
    return {"rows": rows, "batches_without_counts": len(batches) - len(known), "window": window,
            "note": "Blastocysts per cleaved embryo in each batch, and pooled over the last ten. Success by the transfers "
                    "from a batch cannot be shown: no transfer is linked to an IVF batch."
            if rows else "No IVF batch records both cleaved embryos and blastocysts."}


# ── FR7.25: completeness ─────────────────────────────────────────────────────

FIELDS = (("cl_measure_mm", "CL size"), ("bc_score", "Body condition score"), ("heat_observed", "Heat observed"),
          ("heat_day", "Heat day"), ("cl_side", "CL side"), ("protocol", "Protocol"), ("technician", "Technician"),
          ("p4", "Progesterone (P4)"), ("freezing_date", "Freezing date (frozen embryos)"))


def completeness(db: Session, organization_id: int, codes: bool = False) -> dict:
    """SRS FR7.25: how much of each important field is missing, over time, by technician and by farm."""
    from app.models.case_metadata import CaseMetadata
    from app.models.embryo import Embryo
    from app.models.et_transfer import ETTransfer

    p4 = {m.transfer_id for m in db.query(CaseMetadata).filter(CaseMetadata.organization_id == organization_id)
          if (m.data or {}).get("p4_ng_ml") is not None}
    transfers = (db.query(ETTransfer).options(joinedload(ETTransfer.protocol), joinedload(ETTransfer.technician),
                                              joinedload(ETTransfer.embryo).load_only(Embryo.embryo_id, Embryo.fresh_or_frozen,
                                                                                      Embryo.freezing_date))
                 .filter(ETTransfer.organization_id == organization_id, ETTransfer.et_date.isnot(None)).all())

    def missing(t, key):
        if key == "protocol":
            return t.protocol_id is None
        if key == "technician":
            return t.technician_id is None
        if key == "p4":
            return t.transfer_id not in p4
        if key == "freezing_date":
            frozen = t.embryo is not None and t.embryo.fresh_or_frozen == "Frozen"
            return None if not frozen else t.embryo.freezing_date is None
        return getattr(t, key) is None

    def table(groups: dict, minimum: int = 0) -> tuple[list[dict], int]:
        out, hidden = [], 0
        for label in sorted(groups):
            group = groups[label]
            if len(group) < minimum:
                hidden += 1
                continue
            row = {"label": label, "n": len(group), "missing_pct": {}}
            for key, _ in FIELDS:
                flags = [m for m in (missing(t, key) for t in group) if m is not None]
                row["missing_pct"][key] = pct(sum(flags) / len(flags)) if flags else None
            out.append(row)
        return out, hidden

    months, farms, people = defaultdict(list), defaultdict(list), defaultdict(list)
    for t in transfers:
        months[t.et_date.strftime("%Y-%m")].append(t)
        farms[coded("farm", t.farm_location, codes) or "Farm not recorded"].append(t)
        if t.technician:
            people[coded("staff", t.technician.name, codes)].append(t)
    technician_rows, hidden = table(people, TECHNICIAN_MIN_RESULTS)
    whole, _ = table({"All transfers": transfers})
    return {"fields": [{"key": k, "label": label} for k, label in FIELDS], "overall": whole[0] if whole else None,
            "by_month": table(months)[0], "by_farm": table(farms)[0], "by_technician": technician_rows,
            "technicians_hidden": hidden, "minimum": TECHNICIAN_MIN_RESULTS,
            "note": "Missing means no value is recorded; a blank heat cell in the imported records was recorded as No "
                    "(DEC-90), so it counts as recorded. A blank cell in the table means the field does not apply there."}
