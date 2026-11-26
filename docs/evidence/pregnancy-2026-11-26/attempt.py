"""A better pregnancy model from the real records? (the owner, 26 November: do it now). Rules fixed before any result was seen:

* Only what is known before the transfer. Past rates count only results already known then (first check date, or 35 days after the transfer).
* Choose the features and the model on December 2025 (train before it). Then test once on March to May 2026 (train on everything before March), and
  say how many choices were compared.
* Report the AUC pooled over the test and inside each month (a month's own rate cannot lift it), with a 1,000-shuffle null for each.
"""
import re
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
sys.stdout.reconfigure(encoding="utf-8")
R = Path("OVULITE_DATASETS")
rd = lambda f: pd.read_csv(R / f"{f}.csv", encoding="utf-8-sig", low_memory=False)  # noqa: E731
SEED = 42


def build():
    t, c, tr, o = rd("embryo_transfers"), rd("recipient_treatment_cycles"), rd("recipient_treatments"), rd("opu_sessions")
    t["y"] = t.pregnancy_status.map({"Pregnant": 1.0, "Not Pregnant": 0.0})
    for col in ("et_date", "pc1_date", "opu_date", "freezing_date", "synchronisation_date"):
        t[col] = pd.to_datetime(t[col], errors="coerce")
    c = c[c.transfer_id.notna()].drop_duplicates("transfer_id")
    steps = tr.assign(treatment_date=pd.to_datetime(tr.treatment_date, errors="coerce")).groupby("cycle_id").agg(
        n_steps=("step", "size"), first_step=("treatment_date", "min"), last_step=("treatment_date", "max"))
    c = c.merge(steps, left_on="cycle_id", right_index=True, how="left")
    d = t.merge(c.drop(columns=["recipient_id", "et_date", "farm_id", "pregnancy_status", "recipient_tag"]), on="transfer_id", how="left", suffixes=("", "_c"))
    d = d.merge(o[["opu_session_id", "oocytes_retrieved", "donor_count"]], on="opu_session_id", how="left")
    d = d.sort_values(["et_date", "et_number"], kind="stable").reset_index(drop=True)
    num = lambda s: pd.to_numeric(s, errors="coerce")  # noqa: E731
    x = pd.DataFrame(index=d.index)
    # ── what the served model already used ──
    base = {"cl": num(d.cl_size_mm), "stage": num(d.embryo_stage.astype(str).str.extract(r"(\d)")[0]), "bcs": num(d.body_condition_score), "heat_day": num(d.heat_day),
            "frozen": (d.embryo_type == "Frozen").astype(float), "cl_right": (d.cl_side == "Right").astype(float)}
    for k, v in base.items():
        x[k] = v
    x["bcs_missing"] = x.bcs.isna().astype(float)
    # ── new: the treatment sheet, the embryo, the ovary ──
    ov = d.ovarian_status_at_start.fillna("").str.upper()
    x["ov_known"] = (ov != "").astype(float)
    x["ov_cl"] = ov.str.contains("CL").astype(float)
    x["ov_df"] = ov.str.contains("DF").astype(float)
    x["ov_sf_only"] = (ov.str.contains("SF") & ~ov.str.contains("DF|CL")).astype(float)
    x["ov_cavity"] = (ov.str.contains("CAV") | d.cl_side_c.fillna("").str.upper().str.contains("CAV")).astype(float)
    st = d.embryo_stage_c.fillna("").astype(str).str.upper()
    for code in ("XB", "BL", "HX", "BX"):
        x["st_" + code] = st.str.fullmatch(code).astype(float)
    q = d.embryo_quality.fillna("").astype(str).str.upper()
    x["q_letter"] = q.isin(["A", "B"]).astype(float)
    x["q_mixed"] = q.isin(["1,2", "2", "B"]).astype(float)
    kind = d.embryo_type_recorded.fillna("").astype(str)
    x["vit"], x["dt"] = (kind == "Vit").astype(float), (kind == "DT").astype(float)
    x["emb_day"] = num(d.embryo_day.astype(str).str.extract(r"(\d+)")[0]).where(lambda s: s.between(5, 9))
    x["straws"] = num(d.embryos_or_straws)
    x["two_embryos"] = (x.straws == 2).astype(float)
    x["cl_gap"] = (pd.to_datetime(d.cl_check_date, errors="coerce") - d.et_date).dt.days.clip(-10, 10)
    x["days_sync"] = (d.et_date - d.synchronisation_date).dt.days.clip(0, 60)
    x["n_steps"] = d.n_steps
    x["sync_to_last"] = (d.et_date - d.last_step).dt.days.clip(0, 40)
    x["days_opu"] = (d.et_date - d.opu_date).dt.days.clip(0, 400)
    x["days_frozen"] = (d.et_date - d.freezing_date).dt.days.clip(0, 400)
    x["oocytes"], x["pooled"] = d.oocytes_retrieved, (num(d.donor_count) > 1).astype(float)
    x["vettyle"] = (d.culture_media == "Vettyle").astype(float)
    x["heifer"] = (d.cow_or_heifer == "Heifer").astype(float)
    x["rec_hf"] = (d.recipient_breed == "Holstein Friesian").astype(float)
    x["sexed"] = (d.semen_type.fillna("").str.contains("Sex")).astype(float)
    x["farm_main"] = (d.farm_id == "DZF").astype(float)
    for b in ("Grey Brahman", "Holstein Friesian", "Red Brahman", "Braford"):
        x["donor_" + b.split()[0] + b.split()[-1][:1]] = (d.donor_breed == b).astype(float)
    for p in d.protocol.value_counts().index[:4]:
        x["prot_" + re.sub(r"\W", "", p)[:12]] = (d.protocol == p).astype(float)
    x["same_day_n"] = d.groupby("et_date")["et_number"].transform("size")
    # ── the cow's own past, and recent rates known by then ──
    known = d.pc1_date.where(d.pc1_date.notna(), d.et_date + pd.Timedelta(days=35))
    prior_rate, rows = 0.28, []
    keys = {"farm": d.farm_id, "tech": d.et_technician, "prot": d.protocol, "donor": d.donor_id, "sire": d.sire_id, "media": d.culture_media, "type": d.embryo_type}
    for i in range(len(d)):
        now = d.et_date[i]
        past = (known < now) & d.y.notna()
        row = {"cow_past_n": int((d.recipient_id == d.recipient_id[i])[: i].sum()),
               "cow_past_preg": float(d.y[past & (d.recipient_id == d.recipient_id[i])].sum()),
               "cow_past_open": float((1 - d.y[past & (d.recipient_id == d.recipient_id[i])]).sum())}
        prev = d.et_date[(d.recipient_id == d.recipient_id[i]) & (d.et_date < now)]
        row["cow_since"] = float((now - prev.max()).days) if len(prev) else np.nan
        recent = past & (d.et_date >= now - pd.Timedelta(days=120))
        row["recent_all"] = (d.y[recent].sum() + 10 * prior_rate) / (recent.sum() + 10)
        for name, col in keys.items():
            mine = past & (col == col[i])
            row["past_" + name] = (d.y[mine].sum() + 10 * prior_rate) / (mine.sum() + 10)
            row["n_" + name] = int(mine.sum())
        rows.append(row)
    x = pd.concat([x, pd.DataFrame(rows)], axis=1)
    ok = d.y.notna()
    return d[ok].reset_index(drop=True), x[ok].reset_index(drop=True).astype(float)


d, X = build()
y = d.y.to_numpy()
month = d.et_date.dt.to_period("M").astype(str).to_numpy()
GROUPS = {
    "served inputs": ["cl", "stage", "bcs", "heat_day", "frozen", "cl_right", "bcs_missing"] + [c for c in X if c.startswith(("prot_", "donor_"))] + ["days_opu"],
    "+ treatment sheet": None, "+ cow's past": None, "+ recent rates": None}
past = [c for c in X if c.startswith(("cow_",))]
rates = [c for c in X if c.startswith(("past_", "n_")) and c != "n_steps"] + ["recent_all"]
new = [c for c in X if c not in GROUPS["served inputs"] + past + rates]
SETS = {"A served inputs": GROUPS["served inputs"], "B + treatment sheet and embryo": GROUPS["served inputs"] + new, "C B + cow's past": GROUPS["served inputs"] + new + past,
        "D everything, recent rates too": list(X.columns), "E new only": new, "F recent rates only": rates}
MODELS = {
    "logistic (ridge)": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=3000)),
    "logistic (light)": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=3000)),
    "random forest": lambda: RandomForestClassifier(600, min_samples_leaf=8, max_features="sqrt", n_jobs=-1, random_state=SEED),
    "extra trees": lambda: ExtraTreesClassifier(600, min_samples_leaf=8, n_jobs=-1, random_state=SEED),
    "boosting": lambda: HistGradientBoostingClassifier(max_depth=3, learning_rate=0.04, max_iter=150, min_samples_leaf=15, l2_regularization=5.0, random_state=SEED)}
fill = lambda f, train: f.fillna(f[train].median()).fillna(0.0)  # noqa: E731


def scored(cols, make, train, test):
    f = fill(X[cols], train)
    return make().fit(f[train], y[train]).predict_proba(f[test])[:, 1]


def inside(yt, s, m):
    parts = [(roc_auc_score(yt[m == k], s[m == k]), (m == k).sum()) for k in np.unique(m) if 0 < yt[m == k].sum() < (m == k).sum() and (m == k).sum() >= 10]
    return sum(a * n for a, n in parts) / sum(n for _, n in parts)


if __name__ == "__main__":
    print(len(d), "transfers with a result,", int(y.sum()), "pregnant;", X.shape[1], "inputs")
    train = month < "2025-12"
    val = month == "2025-12"
    print(f"\nCHOOSING: trained on {train.sum()} before December, judged on December 2025 ({val.sum()})")
    table = {}
    for s, cols in SETS.items():
        for m, make in MODELS.items():
            table[(s, m)] = roc_auc_score(y[val], scored(cols, make, train, val))
    for (s, m), a in sorted(table.items(), key=lambda kv: -kv[1])[:10]:
        print(f"  {a:.3f}  {s} | {m}")
    best = max(table, key=table.get)
    print(f"chosen of {len(table)}: {best}")
    train, test = month < "2026-03", month >= "2026-03"
    print(f"\nTEST (once): trained on {train.sum()} before March 2026, tested on {test.sum()} from March to May 2026")
    s = scored(SETS[best[0]], MODELS[best[1]], train, test)
    rng = np.random.default_rng(SEED)
    null = np.array([roc_auc_score(rng.permutation(y[test]), s) for _ in range(1000)])
    print(f"  chosen: pooled AUC {roc_auc_score(y[test], s):.3f}, inside months {inside(y[test], s, month[test]):.3f}; shuffled 95%: {np.percentile(null, 2.5):.3f} to {np.percentile(null, 97.5):.3f}")
    print("\nFor the record, every combination on the same test (not used to choose):")
    for name, cols in SETS.items():
        print(f"  {name:34s}", "  ".join(f"{m[:10]} {roc_auc_score(y[test], scored(cols, mk, train, test)):.3f}" for m, mk in MODELS.items()))
