"""The demonstration's model, for the demo's estimates and matching: trained on sample and real records together, labelled on both (DEC-157).

    backend/venv/Scripts/python.exe scripts/train_demo_model.py --csv .work/demo_rank/training.csv --out backups/demo/model/demo-2026-11-26

`--csv` is the demo database's own rows (backend/scripts/export_training_set.py, run against it): the programme's transfers, and the
sample ones (ET 2001 and above, DEC-147). Two parts are kept out of the training and measured with the saved model, so that the page can
say both figures: a fifth of the sample transfers (by donor, so no donor is on both sides) and the programme's later months (March 2026
on). The folder is written outside ml/artifacts/: nothing there changes and the served model stays the one it was. Only a server that names
the folder in OVULITE_DEMO_MODEL (the demo stack) uses it, and every estimate and ranking says what it is, with both figures.
"""
import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

from ml import train_pipeline  # noqa: E402
from ml.config import GROUP_COL, SEED  # noqa: E402
from ml.features import preprocess_for_model  # noqa: E402
from ml.predict import PregnancyPredictor  # noqa: E402

FIRST_SAMPLE_ET = 2001
REAL_LATER = "2026-03-01"


def parts(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    et = pd.to_numeric(df["et_number"], errors="coerce")
    sample = et >= FIRST_SAMPLE_ET
    later = ~sample & (pd.to_datetime(df["et_date"]) >= pd.Timestamp(REAL_LATER))
    donor = df[GROUP_COL].fillna("").astype(str)  # a row with no donor's tag (pandas 3 keeps a blank as missing) stays in the training
    donors = sorted(set(donor[sample]) - {""})
    held = set(np.random.default_rng(SEED).permutation(donors)[: max(1, len(donors) // 5)])
    test = sample & donor.isin(held)
    return {"train": df[~test & ~later], "sample_test": df[test], "real_later": df[later], "sample_train": df[sample & ~test], "real_train": df[~sample & ~later]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--csv", required=True)
    parser.add_argument("--out", required=True, help="A new folder, outside ml/artifacts/")
    args = parser.parse_args()
    out = Path(args.out).resolve()
    if (ROOT / "ml" / "artifacts").resolve() in (out, *out.parents):
        parser.error("not into ml/artifacts/: a new folder there is served as the newest estimate")
    if out.exists():
        parser.error(f"{out} exists already")

    held: dict[str, pd.DataFrame] = {}

    def split(df, *_args, **_kwargs):
        held.update(parts(df))
        return held["train"].reset_index(drop=True), held["sample_test"].reset_index(drop=True)

    train_pipeline.temporal_split = split
    train_pipeline.ARTIFACTS_DIR = out.parent
    result = train_pipeline.run_full_pipeline(csv_path=args.csv, version=out.name)

    model = PregnancyPredictor(version=str(out))  # the saved files, as a server loads them
    figures = {}
    for name in ("sample_test", "real_later"):
        X, y, _, _ = preprocess_for_model(held[name].reset_index(drop=True), fit=False, encoder_map=model.encoder_map)
        figures[name] = (float(roc_auc_score(y, model.model.predict_proba(X)[:, 1])), int(len(y)), float(np.mean(y)))
    meta = json.loads((out / "metadata.json").read_text())
    meta["demonstration"] = {
        "trained_on": date.today().isoformat(), "sample_rows": int(len(held["sample_train"])), "real_rows": int(len(held["real_train"])),
        "auc_sample": round(figures["sample_test"][0], 3), "n_sample_test": figures["sample_test"][1],
        "auc_real_later": round(figures["real_later"][0], 3), "n_real_later": figures["real_later"][1]}
    (out / "metadata.json").write_text(json.dumps(meta, indent=2, default=str))
    manifest = json.loads((out / "manifest.json").read_text())
    manifest["files"]["metadata.json"] = hashlib.sha256((out / "metadata.json").read_bytes()).hexdigest()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    PregnancyPredictor(version=str(out))  # the manifest still holds
    print(json.dumps({"best_model": result["best_model"], **meta["demonstration"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
