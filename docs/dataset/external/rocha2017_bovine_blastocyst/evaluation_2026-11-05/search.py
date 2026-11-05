"""Honest search for the best embryo grader.

Rules, fixed before any result is seen:
- 72 images are locked away (the repo's own stratified split). Choosing happens only on the other 407, by repeated
  cross-validation, with scaling and dimension reduction fitted inside each fold. The locked set is read once, at the end,
  for the one chosen model.
- A shuffled-label run must fall to about the majority rate (40%), or something is leaking.
- "published" features come from the study's software and cannot be computed for a new photo. They are a benchmark only.
"""
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.decomposition import PCA
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier, VotingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import cohen_kappa_score, f1_score
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

warnings.filterwarnings("ignore")
HERE = Path(sys.argv[1])
ROOT = Path(sys.argv[2])
sys.path.insert(0, str(ROOT))

from ml.grading.config import SEED  # noqa: E402
from ml.grading.real_labels import load_labeled_images, stratified_split  # noqa: E402

labels = load_labeled_images()[["figure_name", "grade_class"]]
raw = pd.read_csv(ROOT / "docs/dataset/external/rocha2017_bovine_blastocyst/labels_clean.csv")
raw.columns = [c.strip() for c in raw.columns]
published_cols = list(raw.columns[3:39])
experts = ["MFA Classification", "TGA Classification", "BLC Classification"]
published = raw[["figure_name"] + published_cols + experts].rename(columns={c: f"pub::{c}" for c in published_cols})
published_cols = [f"pub::{c}" for c in published_cols]
published["figure_name"] = published["figure_name"].astype(str).str.strip()
extracted = pd.read_csv(ROOT / "ml/artifacts/grading/extracted/extracted_features.csv").drop(columns=["grade_class"], errors="ignore")
extracted = extracted.rename(columns={c: f"mor::{c}" for c in extracted.columns if c != "figure_name"})
morph_cols = [c for c in extracted.columns if c != "figure_name"]
data = labels.merge(published, on="figure_name").merge(extracted, on="figure_name", how="inner")
deep = {}
for key in ("efficientnet_b0", "resnet50", "convnext_tiny"):
    z = np.load(HERE / f"deep_{key}.npz")
    frame = pd.DataFrame(z["X"], index=z["names"])
    deep[key] = frame.loc[data["figure_name"]].to_numpy()

train_df, val_df, test_df = stratified_split(data, seed=SEED)
fit_names = set(pd.concat([train_df, val_df])["figure_name"])
test_names = set(test_df["figure_name"])
fit_idx = data.index[data["figure_name"].isin(fit_names)].to_numpy()
test_idx = data.index[data["figure_name"].isin(test_names)].to_numpy()
y = data["grade_class"].to_numpy()
print(f"images {len(data)}; choosing on {len(fit_idx)}; locked {len(test_idx)}; majority rate {np.bincount(y).max() / len(y):.3f}", flush=True)
assert len(morph_cols) == 36 and len(published_cols) == 36, (len(morph_cols), len(published_cols))
assert not fit_names & test_names and len(fit_idx) + len(test_idx) == len(data)

X = {
    "morph": data[morph_cols].to_numpy(dtype=float),
    "published (benchmark, not servable)": data[published_cols].apply(pd.to_numeric).to_numpy(dtype=float),
    "efficientnet": deep["efficientnet_b0"],
    "resnet50": deep["resnet50"],
    "convnext": deep["convnext_tiny"],
}
X = {k: np.nan_to_num(v) for k, v in X.items()}
X["morph+efficientnet"] = np.hstack([X["morph"], X["efficientnet"]])
X["morph+resnet50"] = np.hstack([X["morph"], X["resnet50"]])
X["morph+convnext"] = np.hstack([X["morph"], X["convnext"]])
X["morph+all deep"] = np.hstack([X["morph"], X["efficientnet"], X["resnet50"], X["convnext"]])
X["published+convnext (benchmark)"] = np.hstack([X["published (benchmark, not servable)"], X["convnext"]])


def models(wide):
    reduce = [PCA(n_components=40, random_state=SEED)] if wide else []
    return {
        "logistic C=0.1": make_pipeline(StandardScaler(), *reduce, LogisticRegression(C=0.1, max_iter=4000, class_weight="balanced")),
        "logistic C=1": make_pipeline(StandardScaler(), *reduce, LogisticRegression(C=1, max_iter=4000, class_weight="balanced")),
        "svm C=1": make_pipeline(StandardScaler(), *reduce, SVC(C=1, gamma="scale", class_weight="balanced", probability=True, random_state=SEED)),
        "svm C=3": make_pipeline(StandardScaler(), *reduce, SVC(C=3, gamma="scale", class_weight="balanced", probability=True, random_state=SEED)),
        "random forest": make_pipeline(StandardScaler(), *reduce, RandomForestClassifier(n_estimators=400, min_samples_leaf=2, class_weight="balanced", n_jobs=-1, random_state=SEED)),
        "gradient boosting": make_pipeline(StandardScaler(), *reduce, HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200, random_state=SEED)),
    }


cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=4, random_state=SEED)
results = []
for fname, features in X.items():
    wide = features.shape[1] > 100
    for mname, model in models(wide).items():
        scores = []
        for tr, te in cv.split(features[fit_idx], y[fit_idx]):
            m = clone(model).fit(features[fit_idx][tr], y[fit_idx][tr])
            scores.append(float((m.predict(features[fit_idx][te]) == y[fit_idx][te]).mean()))
        results.append({"features": fname, "model": mname, "cv": float(np.mean(scores)), "std": float(np.std(scores))})
    best = max((r for r in results if r["features"] == fname), key=lambda r: r["cv"])
    print(f"{fname:38s} best {best['cv']:.3f} +/- {best['std']:.3f}  ({best['model']})", flush=True)

results.sort(key=lambda r: -r["cv"])
servable = [r for r in results if "benchmark" not in r["features"]]
print("\nTop 8 servable:")
for r in servable[:8]:
    print(f"  {r['cv']:.3f} +/- {r['std']:.3f}  {r['features']} + {r['model']}")
print("Best benchmark (cannot run on a new photo):")
for r in [r for r in results if "benchmark" in r["features"]][:2]:
    print(f"  {r['cv']:.3f} +/- {r['std']:.3f}  {r['features']} + {r['model']}")

# One soft-voting blend of the top three distinct servable models, still chosen only on the fit set.
top = []
for r in servable:
    if all(t["features"] != r["features"] or t["model"] != r["model"] for t in top) and len({t["features"] for t in top} | {r["features"]}) >= len(top) + 1:
        top.append(r)
    if len(top) == 3:
        break


def fitted_probs(r, tr, te):
    wide = X[r["features"]].shape[1] > 100
    m = clone(models(wide)[r["model"]]).fit(X[r["features"]][tr], y[tr])
    return m.predict_proba(X[r["features"]][te])


blend_scores = []
for tr, te in cv.split(fit_idx, y[fit_idx]):
    p = sum(fitted_probs(r, fit_idx[tr], fit_idx[te]) for r in top) / len(top)
    blend_scores.append(float((p.argmax(1) == y[fit_idx][te]).mean()))
blend_cv = float(np.mean(blend_scores))
print(f"\nBlend of {[(t['features'], t['model']) for t in top]}: {blend_cv:.3f} +/- {np.std(blend_scores):.3f}", flush=True)

use_blend = blend_cv > servable[0]["cv"]
chosen = top if use_blend else [servable[0]]
print("CHOSEN:", "blend" if use_blend else f"{servable[0]['features']} + {servable[0]['model']}", flush=True)

# Shuffled-label check on the chosen model.
rng = np.random.default_rng(SEED)
shuffled = []
for _ in range(3):
    y_s = y.copy()
    y_s[fit_idx] = rng.permutation(y[fit_idx])
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=SEED).split(fit_idx, y_s[fit_idx]):
        p = 0
        for r in chosen:
            wide = X[r["features"]].shape[1] > 100
            p = p + clone(models(wide)[r["model"]]).fit(X[r["features"]][fit_idx[tr]], y_s[fit_idx[tr]]).predict_proba(X[r["features"]][fit_idx[te]])
        shuffled.append(float((p.argmax(1) == y_s[fit_idx[te]]).mean()))
print(f"Shuffled labels: {np.mean(shuffled):.3f} (should be about {np.bincount(y[fit_idx]).max() / len(fit_idx):.3f})", flush=True)

# Other honest ways of reading the chosen model, from out-of-fold predictions on the fit set.
oof = np.zeros((len(fit_idx), 3))
for tr, te in StratifiedKFold(5, shuffle=True, random_state=SEED).split(fit_idx, y[fit_idx]):
    for r in chosen:
        oof[te] += fitted_probs(r, fit_idx[tr], fit_idx[te])
oof /= len(chosen)
pred = oof.argmax(1)
yf = y[fit_idx]
e = data.loc[fit_idx, experts].apply(pd.to_numeric, errors="coerce")
unanimous = ((e.iloc[:, 0] == e.iloc[:, 1]) & (e.iloc[:, 1] == e.iloc[:, 2])).to_numpy()
report = {
    "three grades": float((pred == yf).mean()),
    "macro F1": float(f1_score(yf, pred, average="macro")),
    "kappa": float(cohen_kappa_score(yf, pred)),
    "within one grade": float((np.abs(pred - yf) <= 1).mean()),
    "poor (3) vs usable (1,2)": float(((pred == 2) == (yf == 2)).mean()),
    "images all three experts agree on": float((pred[unanimous] == yf[unanimous]).mean()),
    "n unanimous": int(unanimous.sum()),
}
conf = oof.max(1)
for cover in (0.9, 0.75, 0.6, 0.5):
    cut = np.quantile(conf, 1 - cover)
    keep = conf >= cut
    report[f"when it answers only on its most confident {int(cover * 100)}%"] = float((pred[keep] == yf[keep]).mean())
print("\nOut-of-fold on the 407:")
for k, v in report.items():
    print(f"  {k}: {v:.3f}" if isinstance(v, float) else f"  {k}: {v}")

# The locked set: read once, for the chosen model only.
p = 0
for r in chosen:
    p = p + fitted_probs(r, fit_idx, test_idx)
pt = p.argmax(1)
yt = y[test_idx]
k, n = int((pt == yt).sum()), len(yt)
z = 1.96
c = (k / n + z * z / (2 * n)) / (1 + z * z / n)
h = z * np.sqrt(k / n * (1 - k / n) / n + z * z / (4 * n * n)) / (1 + z * z / n)
locked = {"accuracy": k / n, "correct": k, "n": n, "wilson_95": [c - h, c + h], "macro_f1": float(f1_score(yt, pt, average="macro")),
          "kappa": float(cohen_kappa_score(yt, pt)), "within_one": float((np.abs(pt - yt) <= 1).mean()), "poor_vs_usable": float(((pt == 2) == (yt == 2)).mean())}
print(f"\nLOCKED TEST ({k}/{n}): accuracy {k / n:.3f}, 95% range {c - h:.3f}-{c + h:.3f}, macro F1 {locked['macro_f1']:.3f}, kappa {locked['kappa']:.3f}, within one grade {locked['within_one']:.3f}, poor vs usable {locked['poor_vs_usable']:.3f}")
(HERE / "results.json").write_text(json.dumps({"cv": results, "blend_cv": blend_cv, "chosen": chosen, "use_blend": use_blend, "shuffled": float(np.mean(shuffled)), "oof": report, "locked": locked}, indent=1))
