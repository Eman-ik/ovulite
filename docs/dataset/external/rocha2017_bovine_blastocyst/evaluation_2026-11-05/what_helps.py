"""What would raise accuracy? Uses only the 407 selection images; the 72 locked images are not read here."""
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

warnings.filterwarnings("ignore")
ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
from ml.grading.config import SEED  # noqa: E402
from ml.grading.real_labels import load_labeled_images, stratified_split  # noqa: E402

labels = load_labeled_images()[["figure_name", "grade_class"]]
raw = pd.read_csv(ROOT / "docs/dataset/external/rocha2017_bovine_blastocyst/labels_clean.csv")
raw.columns = [c.strip() for c in raw.columns]
pub_cols = list(raw.columns[3:39])
experts = ["MFA Classification", "TGA Classification", "BLC Classification"]
pub = raw[["figure_name"] + pub_cols + experts].rename(columns={c: f"pub::{c}" for c in pub_cols})
pub["figure_name"] = pub["figure_name"].astype(str).str.strip()
ext = pd.read_csv(ROOT / "ml/artifacts/grading/extracted/extracted_features.csv").drop(columns=["grade_class"], errors="ignore")
mor_cols = [f"mor::{c}" for c in ext.columns if c != "figure_name"]
ext = ext.rename(columns={c: f"mor::{c}" for c in ext.columns if c != "figure_name"})
data = labels.merge(pub, on="figure_name").merge(ext, on="figure_name")
train_df, val_df, test_df = stratified_split(data, seed=SEED)
fit = data[data["figure_name"].isin(set(pd.concat([train_df, val_df])["figure_name"]))].reset_index(drop=True)
assert not set(fit["figure_name"]) & set(test_df["figure_name"]) and len(fit) == 407
y = fit["grade_class"].to_numpy()
M = np.nan_to_num(fit[mor_cols].to_numpy(dtype=float))
P = np.nan_to_num(fit[[f"pub::{c}" for c in pub_cols]].apply(pd.to_numeric).to_numpy(dtype=float))
e = fit[experts].apply(pd.to_numeric, errors="coerce").to_numpy()
agreed = (e[:, 0] == e[:, 1]) & (e[:, 1] == e[:, 2])
svm = make_pipeline(StandardScaler(), SVC(C=1, gamma="scale", class_weight="balanced", random_state=SEED))
cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=4, random_state=SEED)
rng = np.random.default_rng(SEED)


def score(model, X, target=None, train_mask=None, frac=None, repeats=None):
    out = []
    t = y if target is None else target
    splitter = cv if repeats is None else RepeatedStratifiedKFold(n_splits=5, n_repeats=repeats, random_state=SEED)
    for tr, te in splitter.split(X, y):
        if train_mask is not None:
            tr = tr[train_mask[tr]]
        if frac is not None:
            tr = rng.choice(tr, size=int(len(tr) * frac), replace=False)
        out.append(float((clone(model).fit(X[tr], t[tr]).predict(X[te]) == t[te]).mean()))
    return np.mean(out), np.std(out)


print("Baseline, morphometric SVM, three grades:", "%.3f +/- %.3f" % score(svm, M), flush=True)
print("\n(a) More images? Accuracy by training size")
for frac in (0.25, 0.5, 0.75, 1.0):
    print(f"   {int(frac * 325):4d} training images: %.3f +/- %.3f" % score(svm, M, frac=frac), flush=True)

print("\n(b) Cleaner grades? Train only on images all three graders agree on")
print("   tested on every image: %.3f +/- %.3f" % score(svm, M, train_mask=agreed), flush=True)
out, unanimous_out = [], []
for tr, te in cv.split(M, y):
    m = clone(svm).fit(M[tr][agreed[tr]], y[tr][agreed[tr]])
    keep = te[agreed[te]]
    unanimous_out.append(float((m.predict(M[keep]) == y[keep]).mean()))
print(f"   tested only on agreed images: {np.mean(unanimous_out):.3f} +/- {np.std(unanimous_out):.3f}  ({int(agreed.sum())} of {len(y)} images agree)", flush=True)

print("\n(c) A neural network with feature selection, like the study's approach (choosing the best here flatters it slightly)")
best = []
for name, X in (("our measurements", M), ("study's measurements", P)):
    for k in (12, 20, 36):
        for hidden in ((16,), (32, 16)):
            for alpha in (1e-3, 1e-1):
                net = make_pipeline(StandardScaler(), SelectKBest(f_classif, k=k), MLPClassifier(hidden_layer_sizes=hidden, alpha=alpha, max_iter=1500, random_state=SEED))
                m, s = score(net, X, repeats=1)
                best.append((m, s, name, k, hidden, alpha))
    top = max(b for b in best if b[2] == name)
    print(f"   {name}: best {top[0]:.3f} +/- {top[1]:.3f}  (k={top[3]}, layers={top[4]}, alpha={top[5]})", flush=True)

print("\n(d) A different question: poor (3) against usable (1, 2), with a model trained for that question")
poor = (y == 2).astype(int)
print("   always guessing 'usable':", round(float((poor == 0).mean()), 3))
print("   our measurements: %.3f +/- %.3f" % score(svm, M, target=poor), flush=True)
good = (y == 0).astype(int)
print("\n(e) Good (1) against the rest: always guessing 'not good' scores", round(float((good == 0).mean()), 3))
print("   our measurements: %.3f +/- %.3f" % score(svm, M, target=good), flush=True)
