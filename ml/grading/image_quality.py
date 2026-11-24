"""Whether an image can be graded at all (SRS FR6.15; Phase 7g, DEC-145).

A blurred, too dark or too bright, or wrongly magnified image is refused, or given a low-confidence answer, with the
reason. What is usual comes from the published images the grader was fitted on (407; never the 72 locked ones), measured
once by `python -m ml.grading.measure_image_quality` into `image_quality_reference.json`:

* outside the middle 99% of them on a measure: the answer is low confidence, and says so;
* outside their whole range by more than a quarter of it: refused. The grader was never tested on such an image, so any
  answer would be a guess.

Measured at the width the grader measures at, inside the embryo's disc, so the background does not count.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from .morphometrics import BlastocystNotFound, locate_blastocyst, prepare, _disc

REFERENCE = Path(__file__).resolve().parent / "image_quality_reference.json"
# measure -> (too low, too high), in words
MEASURES = {
    "sharpness": ("it is blurred", "it is sharper or noisier than any image the grader was tested on"),
    "brightness": ("it is too dark", "it is too bright"),
    "contrast": ("it has too little contrast", "it has too much contrast"),
    "size": ("the embryo is too small in it (wrong magnification)", "the embryo is too large in it (wrong magnification)"),
}
MARGIN = 0.25  # of the reference range, beyond it


def measure(image_bytes: bytes) -> dict[str, float]:
    """Sharpness (log variance of the Laplacian), brightness, contrast, and the embryo's radius as a share of the width."""
    grey = prepare(image_bytes)
    cx, cy, radius = locate_blastocyst(grey)
    disc = _disc(grey.shape, cx, cy, radius)
    if not disc.any():
        raise BlastocystNotFound("the located disc lies outside the image")
    laplacian = cv2.Laplacian(grey, cv2.CV_64F)
    inside = grey[disc].astype(np.float64)
    return {"sharpness": float(np.log10(1.0 + laplacian[disc].var())), "brightness": float(inside.mean()),
            "contrast": float(inside.std()), "size": float(radius) / grey.shape[1]}


@lru_cache(maxsize=1)
def reference() -> dict:
    return json.loads(REFERENCE.read_text(encoding="utf-8"))


def judge(values: dict[str, float]) -> dict:
    """{"verdict": "usual" | "doubtful" | "refused", "reasons": [...], "values": {...}}"""
    doubtful, refused = [], []
    for name, (low_words, high_words) in MEASURES.items():
        ref, value = reference()["measures"][name], values[name]
        reach = MARGIN * (ref["max"] - ref["min"])
        if value < ref["min"] - reach:
            refused.append(low_words)
        elif value > ref["max"] + reach:
            refused.append(high_words)
        elif value < ref["p0_5"]:
            doubtful.append(low_words)
        elif value > ref["p99_5"]:
            doubtful.append(high_words)
    verdict = "refused" if refused else "doubtful" if doubtful else "usual"
    return {"verdict": verdict, "reasons": refused or doubtful, "values": {k: round(v, 4) for k, v in values.items()}}


def check(image_bytes: bytes) -> dict:
    return judge(measure(image_bytes))
