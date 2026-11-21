"""Option A of the embryo grader: poor (grade 3) against usable (grades 1 and 2).

The owner chose it for the demo on 17 November 2026 (DEC-107): "the grader follows option A: poor (grade 3) against
usable (1 and 2), the best tested model (about 77 to 83%), with the three-grade figure (60 to 64%) stated beside it,
pending the vet team's confirmation that grades 1 and 2 are both usable (OI-19)". The evaluation of 5 November is in
docs/dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md.

Rules, fixed in this file before it was run (demo critical path step 14):

1. The images and labels are the 479 Rocha et al. 2017 images with a majority grade; the inputs are this project's 36
   measurements (ml/grading/morphometrics.py), the only inputs a new photo can have. Twenty images are measured again
   first, and the run stops if any measurement differs from the stored file: what is served must be what was trained.
2. The 72 locked images are the 5 November split (``stratified_split`` with the project seed, on the data built as that
   evaluation built it). They were read once on 5 November, for the three-grade model. Nothing here reads them before
   step 5.
3. Four candidates, each scaled inside its folds, compared on the other 407 by the same repeated cross-validation
   (5 folds, 4 repeats, stratified on the three grades), scored as poor-against-usable accuracy:
     a. the 5 November three-grade SVM (C=1), read as poor against usable;
     b. an SVM (C=1) trained for poor against usable;
     c. an SVM (C=3) trained for poor against usable;
     d. a logistic regression (C=1) trained for poor against usable.
   Every candidate answers "poor" when its probability of poor is at least 0.5 (for the three-grade model, the grade
   3 probability against grades 1 and 2 together; 5 November read it by the likeliest grade instead, so its 83.3% is
   not this reading). The highest mean is chosen. A shuffled-label run of the chosen one must fall to about the
   "always usable" rate.
4. The low-confidence line is fixed here, not tuned: an answer whose own probability is below 0.60 is shown as low
   confidence. How often such answers were right is measured, on the 407 (out of fold) and on the 72.
5. The chosen model, fitted on the 407, reads the 72 once. Reported: accuracy with its 95% Wilson interval, the share of
   poor and of usable images it found, the "always usable" rate on the same 72, and whether the interval's lower end
   clears that rate (AIG-8). The installed model is this one, fitted on the 407: the figures shown are its own.

    python -m ml.grading.train_option_a            (refuses to run twice: a second run re-reads the locked images)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from .config import PROJECT_ROOT, SEED
from .morphometrics import FEATURE_NAMES, extract_features
from .real_labels import load_labeled_images, stratified_split
from ml.model_inputs import check_training_inputs

CARD_DIR = PROJECT_ROOT / "docs" / "dataset" / "external" / "rocha2017_bovine_blastocyst"
ARTIFACT_DIR = PROJECT_ROOT / "ml" / "artifacts" / "grading" / "option_a_v1"
EVIDENCE_DIR = CARD_DIR / "evaluation_2026-11-18_option_a"
LOW_CONFIDENCE = 0.60
POOR = 2  # grade_class is 0-based: 0 = grade 1, 1 = grade 2, 2 = grade 3
THREE_GRADE_LOCKED = {"correct": 46, "n": 72, "accuracy": 46 / 72, "wilson_95": [0.5235, 0.7402],
                      "source": "evaluation_2026-11-05/results.json"}


def wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(centre - half, 4), round(centre + half, 4)]


def candidates() -> dict:
    svm = lambda c: make_pipeline(StandardScaler(), SVC(C=c, gamma="scale", class_weight="balanced", probability=True,
                                                        random_state=SEED))
    return {
        "a. three-grade SVM C=1, read as poor against usable": ("three_grades", svm(1)),
        "b. SVM C=1 trained for poor against usable": ("binary", svm(1)),
        "c. SVM C=3 trained for poor against usable": ("binary", svm(3)),
        "d. logistic regression C=1 trained for poor against usable": ("binary", make_pipeline(
            StandardScaler(), LogisticRegression(C=1, max_iter=4000, class_weight="balanced"))),
    }


def poor_probability(kind: str, model, X) -> np.ndarray:
    """The probability that each image is poor, whichever question the model was trained on."""
    proba = model.predict_proba(X)
    classes = list(model.classes_)
    return proba[:, classes.index(POOR)] if kind == "three_grades" else proba[:, classes.index(1)]


def fit(kind: str, model, X, y):
    return clone(model).fit(X, y if kind == "three_grades" else (y == POOR).astype(int))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repeat", action="store_true", help="run again although the locked images were read")
    args = parser.parse_args()
    if (EVIDENCE_DIR / "results.json").exists() and not args.repeat:
        sys.exit(f"{EVIDENCE_DIR / 'results.json'} exists: the locked images were read. A second run is a repeat of "
                 "the test, not a new one; pass --repeat to run it anyway.")
    started = time.time()

    # 1. The data, built as the 5 November evaluation built it, so the split is the same.
    labels = load_labeled_images()[["figure_name", "grade_class", "image_path"]]
    raw = pd.read_csv(CARD_DIR / "labels_clean.csv")
    raw.columns = [c.strip() for c in raw.columns]
    published = raw[["figure_name"]].copy()
    published["figure_name"] = published["figure_name"].astype(str).str.strip()
    extracted = pd.read_csv(PROJECT_ROOT / "ml/artifacts/grading/extracted/extracted_features.csv").drop(
        columns=["grade_class"], errors="ignore")
    data = labels.merge(published, on="figure_name").merge(extracted, on="figure_name", how="inner")
    assert list(FEATURE_NAMES) == [c for c in extracted.columns if c != "figure_name"], "feature order changed"
    assert len(data) == 479, len(data)

    rng = np.random.default_rng(SEED)
    for i in rng.choice(len(data), size=20, replace=False):
        fresh = extract_features(data.loc[i, "image_path"])
        stored = data.loc[i, list(FEATURE_NAMES)].astype(float).to_numpy()
        if not np.allclose([fresh[name] for name in FEATURE_NAMES], stored, rtol=1e-6, atol=1e-6, equal_nan=True):
            sys.exit(f"{data.loc[i, 'figure_name']}: the stored measurements differ from a fresh one; re-extract first")
    print("20 images measured again: the stored measurements match", flush=True)

    # 2. The locked images.
    train_df, val_df, test_df = stratified_split(data, seed=SEED)
    fit_idx = data.index[data["figure_name"].isin(set(pd.concat([train_df, val_df])["figure_name"]))].to_numpy()
    test_idx = data.index[data["figure_name"].isin(set(test_df["figure_name"]))].to_numpy()
    assert len(fit_idx) == 407 and len(test_idx) == 72 and not set(fit_idx) & set(test_idx)
    check_training_inputs("option_a_grader", FEATURE_NAMES)  # SRS AIG-10
    X = np.nan_to_num(data[list(FEATURE_NAMES)].to_numpy(dtype=float))
    y = data["grade_class"].to_numpy()
    Xf, yf, poor_f = X[fit_idx], y[fit_idx], (y[fit_idx] == POOR)
    print(f"choosing on {len(fit_idx)} images ({poor_f.mean():.3f} poor); {len(test_idx)} locked", flush=True)

    # 3. The four candidates, by the same folds.
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=4, random_state=SEED)
    folds = list(cv.split(Xf, yf))
    compared = {}
    for name, (kind, model) in candidates().items():
        scores = []
        for tr, te in folds:
            m = fit(kind, model, Xf[tr], yf[tr])
            scores.append(float(((poor_probability(kind, m, Xf[te]) >= 0.5) == poor_f[te]).mean()))
        compared[name] = {"kind": kind, "cv_mean": float(np.mean(scores)), "cv_std": float(np.std(scores))}
        print(f"  {compared[name]['cv_mean']:.3f} +/- {compared[name]['cv_std']:.3f}  {name}", flush=True)
    chosen = max(compared, key=lambda n: compared[n]["cv_mean"])
    kind, model = candidates()[chosen]
    print(f"CHOSEN: {chosen}", flush=True)

    shuffled = []
    for repeat in range(3):
        y_s = np.random.default_rng(SEED + repeat).permutation(yf)
        for tr, te in StratifiedKFold(5, shuffle=True, random_state=SEED).split(Xf, y_s):
            m = fit(kind, model, Xf[tr], y_s[tr])
            shuffled.append(float(((poor_probability(kind, m, Xf[te]) >= 0.5) == (y_s[te] == POOR)).mean()))
    always_usable_fit = float(1 - poor_f.mean())
    print(f"shuffled labels: {np.mean(shuffled):.3f} (always 'usable' on the 407: {always_usable_fit:.3f})", flush=True)

    # 4. Out of fold on the 407: how often a low-confidence answer was right.
    oof = np.zeros(len(fit_idx))
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=SEED).split(Xf, yf):
        oof[te] = poor_probability(kind, fit(kind, model, Xf[tr], yf[tr]), Xf[te])

    def by_confidence(p_poor, truth):
        answer_poor = p_poor >= 0.5
        own = np.where(answer_poor, p_poor, 1 - p_poor)
        right = answer_poor == truth
        low = own < LOW_CONFIDENCE
        return {"low_confidence_share": float(low.mean()),
                "low_confidence_correct": int(right[low].sum()), "low_confidence_n": int(low.sum()),
                "confident_correct": int(right[~low].sum()), "confident_n": int((~low).sum())}

    oof_report = {"accuracy": float(((oof >= 0.5) == poor_f).mean()), **by_confidence(oof, poor_f)}
    print("out of fold on the 407:", oof_report, flush=True)

    # 5. The locked images, read once, by the chosen model fitted on the 407.
    final = fit(kind, model, Xf, yf)
    p_test = poor_probability(kind, final, X[test_idx])
    truth = y[test_idx] == POOR
    answer = p_test >= 0.5
    k, n = int((answer == truth).sum()), len(truth)
    always_usable = float(1 - truth.mean())
    interval = wilson(k, n)
    locked = {
        "correct": k, "n": n, "accuracy": k / n, "wilson_95": interval,
        "poor_found": int((answer & truth).sum()), "poor_n": int(truth.sum()),
        "usable_found": int((~answer & ~truth).sum()), "usable_n": int((~truth).sum()),
        "always_usable": always_usable, "beats_always_usable": interval[0] > always_usable,
        **by_confidence(p_test, truth),
    }
    print(f"LOCKED TEST: {k}/{n} = {k / n:.3f}, 95% range {interval[0]:.3f}-{interval[1]:.3f}; always 'usable' "
          f"{always_usable:.3f}; poor found {locked['poor_found']}/{locked['poor_n']}, usable found "
          f"{locked['usable_found']}/{locked['usable_n']}", flush=True)

    # The installed model and what it was shown to do.
    import joblib
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    trained_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    joblib.dump({"model": final, "kind": kind, "features": list(FEATURE_NAMES), "poor_class": POOR if kind ==
                 "three_grades" else 1}, ARTIFACT_DIR / "model.joblib")
    digest = hashlib.sha256((ARTIFACT_DIR / "model.joblib").read_bytes()).hexdigest()
    results = {
        "question": "poor (grade 3) against usable (grades 1 and 2)",
        "trained_at": trained_at, "model_sha256": digest, "chosen": chosen, "compared": compared,
        "shuffled_labels": float(np.mean(shuffled)), "always_usable_on_the_407": always_usable_fit,
        "out_of_fold": oof_report, "locked": locked, "three_grade_locked": THREE_GRADE_LOCKED,
        "low_confidence_below": LOW_CONFIDENCE, "fitted_on": len(fit_idx),
        "data": {"source": "Rocha et al. 2017, Scientific Data, doi:10.1038/sdata.2017.192; images CC0",
                 "species": "Bos indicus", "images": 479,
                 "label": "the majority grade of three embryologists (IETS 1, 2, 3)",
                 "inputs": "this project's 36 measurements of each image (ml/grading/morphometrics.py)"},
        "locked_history": "These 72 images were read once on 5 November 2026 for the three-grade model; this run "
                          "read them once more, for this model only, after choosing it on the other 407.",
        "seconds": round(time.time() - started, 1),
    }
    (ARTIFACT_DIR / "metadata.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    (EVIDENCE_DIR / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(f"installed {ARTIFACT_DIR / 'model.joblib'} (sha256 {digest[:16]}); results in {EVIDENCE_DIR}", flush=True)


if __name__ == "__main__":
    main()
