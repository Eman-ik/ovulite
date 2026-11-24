"""What is usual in an image the grader was fitted on (SRS FR6.15): writes ml/grading/image_quality_reference.json.

    python -m ml.grading.measure_image_quality

Reads the 407 images the grader was fitted on, never the 72 locked ones (they were read once, for its test). Nothing is
trained: four numbers per image, their range and their middle 99%. It then reports, on the same images, how often the
rule refuses or doubts them as they are, blurred, darkened, and at another magnification.
"""
from __future__ import annotations

import json
from datetime import date

import cv2
import numpy as np
import pandas as pd

from .config import PROJECT_ROOT, SEED
from .image_quality import MEASURES, REFERENCE, judge, measure, reference
from .morphometrics import BlastocystNotFound
from .real_labels import load_labeled_images, stratified_split


def fitted_images() -> pd.DataFrame:
    """The images of the grader's training and validation split, as train_option_a built it."""
    labels = load_labeled_images()[["figure_name", "grade_class", "image_path"]]
    raw = pd.read_csv(PROJECT_ROOT / "docs/dataset/external/rocha2017_bovine_blastocyst/labels_clean.csv")
    raw.columns = [c.strip() for c in raw.columns]
    raw["figure_name"] = raw["figure_name"].astype(str).str.strip()
    extracted = pd.read_csv(PROJECT_ROOT / "ml/artifacts/grading/extracted/extracted_features.csv")[["figure_name"]]
    data = labels.merge(raw[["figure_name"]], on="figure_name").merge(extracted, on="figure_name")
    train, val, test = stratified_split(data, seed=SEED)
    fitted = pd.concat([train, val])
    assert len(fitted) == 407 and not set(fitted["figure_name"]) & set(test["figure_name"])
    return fitted


def _encode(image: np.ndarray) -> bytes:
    return cv2.imencode(".png", image)[1].tobytes()


def _zoom(image: np.ndarray, factor: float) -> np.ndarray:
    """The same embryo at another magnification: smaller on a plain ground, or cropped and enlarged."""
    h, w = image.shape[:2]
    if factor < 1:
        small = cv2.resize(image, (int(w * factor), int(h * factor)), interpolation=cv2.INTER_AREA)
        out = np.full_like(image, int(np.median(image)))
        y, x = (h - small.shape[0]) // 2, (w - small.shape[1]) // 2
        out[y:y + small.shape[0], x:x + small.shape[1]] = small
        return out
    ch, cw = int(h / factor), int(w / factor)
    y, x = (h - ch) // 2, (w - cw) // 2
    return cv2.resize(image[y:y + ch, x:x + cw], (w, h), interpolation=cv2.INTER_CUBIC)


def main() -> None:
    paths = list(fitted_images()["image_path"])
    values = []
    for path in paths:
        values.append(measure(_encode(cv2.imread(str(path)))))
    frame = pd.DataFrame(values)
    out = {"images": len(frame), "measured_on": date.today().isoformat(),
           "source": "the 407 published images the grader was fitted on (Rocha et al. 2017); the 72 locked images are not read",
           "measures": {m: {"min": round(float(frame[m].min()), 4), "p0_5": round(float(frame[m].quantile(0.005)), 4),
                            "median": round(float(frame[m].median()), 4), "p99_5": round(float(frame[m].quantile(0.995)), 4),
                            "max": round(float(frame[m].max()), 4)} for m in MEASURES}}
    REFERENCE.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    reference.cache_clear()
    print(json.dumps(out["measures"], indent=1))
    changes = {"as they are": lambda i: i, "blurred (sigma 4 at 1280)": lambda i: cv2.GaussianBlur(i, (0, 0), 4),
               "blurred (sigma 8)": lambda i: cv2.GaussianBlur(i, (0, 0), 8), "darkened to 40%": lambda i: (i * 0.4).astype(np.uint8),
               "darkened to 15%": lambda i: (i * 0.15).astype(np.uint8), "half the magnification": lambda i: _zoom(i, 0.5),
               "1.6 times the magnification": lambda i: _zoom(i, 1.6)}
    for name, change in changes.items():
        counts = {"usual": 0, "doubtful": 0, "refused": 0}
        for path in paths[::4]:
            try:
                counts[judge(measure(_encode(change(cv2.imread(str(path))))))["verdict"]] += 1
            except BlastocystNotFound:
                counts["refused"] += 1
        print(name, counts)


if __name__ == "__main__":
    main()
