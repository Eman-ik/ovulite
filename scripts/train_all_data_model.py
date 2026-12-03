"""The demonstration's model on every row: the programme's transfers and the sample ones together (owner, 3 December 2026; DEC-162).

    backend/venv/Scripts/python.exe scripts/train_all_data_model.py --csv .work/train_all/training.csv --out backups/demo/model/all-data-2026-12-03

`--csv` is the demo database's own rows (backend/scripts/export_training_set.py, run against it): the programme's transfers and the sample
ones (ET 2001 and above, DEC-147). Unlike scripts/train_demo_model.py (DEC-157), nothing is kept out of the saved model; so that every figure
is still measured on rows the measured model had not seen, the figures come from two other fits with the same steps:

A. Donor-grouped 5-fold cross-validation over every row (each transfer estimated by a model that never saw its donor), given apart for the
   programme's transfers and for the samples: the samples are far more often pregnant than the programme's transfers (each share is
   measured and written in the report), so a model that only tells one from the other already scores well on all rows together, and only
   the programme's figure speaks about real cows.
B. Trained on every row before March 2026, tested on the programme's transfers from March 2026.

The saved model is chosen by its cross-validated ROC-AUC on the programme's transfers. The pipeline's own holdout figures would be measured
on rows it trained on, so metadata.json keeps them only as `*_in_sample`, and MODEL_COMPARISON.md is written from A and B. The folder is
outside ml/artifacts/: the served model stays the one it was. Only a server that names it in OVULITE_DEMO_MODEL (the demo stack) uses it,
and every estimate and ranking there says what it is (`app/services/demonstration.py`).
"""
import argparse
import hashlib
import json
import sys
import warnings
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import confusion_matrix, roc_auc_score  # noqa: E402
from sklearn.model_selection import StratifiedGroupKFold  # noqa: E402

from ml import train_pipeline  # noqa: E402
from ml.config import GROUP_COL, LOGISTIC_PARAMS, SEED, TARGET_COL  # noqa: E402
from ml.features import build_feature_matrix, preprocess_for_model  # noqa: E402
from ml.model_inputs import check_training_inputs  # noqa: E402
from ml.predict import PregnancyPredictor  # noqa: E402

FIRST_SAMPLE_ET = 2001
REAL_LATER = pd.Timestamp("2026-03-01")


def figures(y, p) -> dict:
    y, p = np.asarray(y), np.asarray(p)
    tn, fp, fn, tp = confusion_matrix(y, (p >= 0.5).astype(int), labels=[0, 1]).ravel()
    rng = np.random.default_rng(SEED)
    boot = [roc_auc_score(y[i], p[i]) for i in (rng.integers(0, len(y), len(y)) for _ in range(1000)) if len(set(y[i])) == 2]
    sens = tp / (tp + fn) if tp + fn else float("nan")
    spec = tn / (tn + fp) if tn + fp else float("nan")
    return {"n": int(len(y)), "pregnant": int(y.sum()), "auc": round(float(roc_auc_score(y, p)), 3),
            "auc_95": [round(float(np.percentile(boot, 2.5)), 3), round(float(np.percentile(boot, 97.5)), 3)],
            "accuracy": round(float((tp + tn) / len(y)), 3), "balanced_accuracy": round(float((sens + spec) / 2), 3),
            "sensitivity": round(float(sens), 3), "specificity": round(float(spec), 3),
            "always_the_commoner_answer": round(float(max(y.mean(), 1 - y.mean())), 3),
            "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}}


def labels(df: pd.DataFrame) -> np.ndarray:
    return df[TARGET_COL].astype(int).to_numpy()


def fit_predict(train: pd.DataFrame, test: pd.DataFrame) -> dict:
    X_tr, y_tr, names, enc = preprocess_for_model(train.reset_index(drop=True), fit=True)
    check_training_inputs("pregnancy_all_data", names)  # SRS AIG-10
    X_te, _, _, _ = preprocess_for_model(test.reset_index(drop=True), fit=False, encoder_map=enc)
    out = {"logistic": LogisticRegression(**LOGISTIC_PARAMS).fit(X_tr, y_tr).predict_proba(X_te)[:, 1]}
    xgb = train_pipeline.train_xgboost(X_tr, y_tr, X_te, labels(test))  # the test labels only fill its eval_set; no early stopping
    if xgb.get("model") is not None:
        out["xgboost"] = xgb["model"].predict_proba(X_te)[:, 1]
    return out


def report(a: dict) -> str:
    def row(name, f):
        c = f["confusion"]
        return (f"| {name} | {f['n']:,} | {f['auc']:.3f} ({f['auc_95'][0]:.2f} to {f['auc_95'][1]:.2f}) | {f['accuracy']:.1%} "
                f"| {f['always_the_commoner_answer']:.1%} | {f['balanced_accuracy']:.3f} | {f['sensitivity']:.1%} | {f['specificity']:.1%} "
                f"| {c['tn']} / {c['fp']} / {c['fn']} / {c['tp']} |")
    lines = ["# Pregnancy model on every row: the programme's transfers and the demonstration's samples", "",
             f"Trained {a['trained_on']} on {a['rows']:,} transfers with a first-check result: {a['real_rows']} of the programme's and "
             f"{a['sample_rows']:,} samples (ET 2001 and above, made for showing the screens, DEC-147). Served by the demonstration only "
             "(OVULITE_DEMO_MODEL); not the model in use elsewhere.", "",
             "Every figure is measured on transfers the model being measured had not seen. The figures on **real** transfers are the ones "
             f"that speak about real cows: samples are {a['pregnant_sample']:.0%} pregnant and real transfers {a['pregnant_real']:.0%}, so a "
             "model that only tells a sample from a real record already scores well on all rows together.", "",
             "| Measured on | Transfers | ROC-AUC (95% range) | Accuracy | Always the commoner answer | Balanced accuracy "
             "| Pregnant found (sensitivity) | Open found (specificity) | TN / FP / FN / TP |",
             "|---|---|---|---|---|---|---|---|---|"]
    for name in ("logistic", "xgboost"):
        c = a["cross_validated"][name]
        lines += [row(f"{name}: all rows (cross-validated)", c["all"]), row(f"{name}: real transfers (cross-validated)", c["real"]),
                  row(f"{name}: samples (cross-validated)", c["sample"]),
                  row(f"{name}: real, March 2026 on (trained on all before)", a["later_months_real"][name])]
    lines += ["", f"**Saved:** {a['chosen']}, chosen by its cross-validated ROC-AUC on the real transfers. Threshold 0.5. The pipeline's own "
              "holdout figures were measured on the rows it trained on; metadata.json keeps them only as `*_in_sample`.", ""]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", required=True, help="A new folder, outside ml/artifacts/")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    if (ROOT / "ml" / "artifacts").resolve() in (out, *out.parents):
        ap.error("not into ml/artifacts/: a new folder there is served as the newest estimate")
    if out.exists():
        ap.error(f"{out} exists already")

    df = build_feature_matrix(args.csv)
    sample = (pd.to_numeric(df["et_number"], errors="coerce") >= FIRST_SAMPLE_ET).to_numpy()
    y = labels(df)
    print(f"rows with a first-check result: {len(df)} (real {int((~sample).sum())}, sample {int(sample.sum())}); "
          f"pregnant: real {y[~sample].mean():.1%}, sample {y[sample].mean():.1%}")

    # A. Donor-grouped cross-validation over every row
    groups = df[GROUP_COL].fillna("").astype(str).to_numpy()
    groups = np.where(groups == "", [f"row-{i}" for i in range(len(df))], groups)  # a row with no donor is its own group
    oof = {k: np.full(len(df), np.nan) for k in ("logistic", "xgboost")}
    for tr, te in StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED).split(df, y, groups):
        for k, p in fit_predict(df.iloc[tr], df.iloc[te]).items():
            oof[k][te] = p
    cv = {k: {"all": figures(y, p), "real": figures(y[~sample], p[~sample]), "sample": figures(y[sample], p[sample])}
          for k, p in oof.items() if not np.isnan(p).all()}

    # B. The programme's later months, trained on every row before them
    later = (~sample) & (pd.to_datetime(df["et_date"]) >= REAL_LATER).to_numpy()
    later_fig = {k: figures(y[later], p) for k, p in fit_predict(df[~later], df[later]).items()}

    # The saved model: the pipeline's own steps on every row
    best = max(cv, key=lambda k: cv[k]["real"]["auc"])
    train_pipeline.temporal_split = lambda frame, *a, **k: (frame, frame)
    train_pipeline._select_best_model = lambda results: best
    train_pipeline.ARTIFACTS_DIR = out.parent
    train_pipeline.run_full_pipeline(csv_path=args.csv, version=out.name)

    meta = json.loads((out / "metadata.json").read_text())
    for entry in meta.get("models", {}).values():
        for key in ("holdout_metrics", "calibrated_metrics"):
            if key in entry:
                entry[f"{key}_in_sample"] = entry.pop(key)
    a = {"trained_on": date.today().isoformat(), "rows": int(len(df)), "real_rows": int((~sample).sum()), "sample_rows": int(sample.sum()),
         "chosen": best, "cross_validated": cv, "later_months_real": later_fig,
         "pregnant_real": round(float(y[~sample].mean()), 3), "pregnant_sample": round(float(y[sample].mean()), 3)}
    meta["all_data"] = a
    meta["demonstration"] = {  # what app/services/demonstration.py says on every estimate and ranking
        "trained_on": a["trained_on"], "sample_rows": a["sample_rows"], "real_rows": a["real_rows"],
        "auc_sample": cv[best]["sample"]["auc"], "n_sample_test": cv[best]["sample"]["n"],
        "auc_real_later": later_fig[best]["auc"], "n_real_later": later_fig[best]["n"],
        "how_measured": "auc_sample: donor-grouped 5-fold cross-validation over every row; auc_real_later: the same steps trained on every "
                        "row before March 2026, tested on the programme's transfers from March 2026. The saved model is trained on every row."}
    (out / "metadata.json").write_text(json.dumps(meta, indent=2, default=str))
    (out / "MODEL_COMPARISON.md").write_text(report(a), encoding="utf-8")
    manifest = json.loads((out / "manifest.json").read_text())
    for name in ("metadata.json", "MODEL_COMPARISON.md"):
        manifest["files"][name] = hashlib.sha256((out / name).read_bytes()).hexdigest()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    PregnancyPredictor(version=str(out))  # loads as a server would, its manifest checked
    print(json.dumps({"chosen": best, "cross_validated": cv, "later_months_real": later_fig}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
