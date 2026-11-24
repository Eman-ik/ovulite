"""Which regions the grader's answer rests on (SRS FR6.7; Phase 7g, DEC-145).

The served grader reads 36 measurements, not pixels, so there is no gradient to draw. Instead each part of the embryo is
covered in turn (with the embryo's own mean grey) and the same model answers again on the covered image: where covering
lowers the probability of its answer, that part supported it. The embryo is located once, on the whole image, so covering
a part never moves it. It comes from the model that gave the answer, and it explains that answer only: it is not a map of
the embryo's quality.
"""
from __future__ import annotations

import cv2
import numpy as np

from .morphometrics import _disc, features_of, locate_blastocyst, prepare

CELLS = 8          # across the embryo's disc
MIN_OVERLAP = 0.5  # a cell mostly outside the embryo is left out


def _probability(classifier, grey: np.ndarray, circle: tuple[int, int, int], answer: str) -> float:
    measured = features_of(grey, *circle)
    row = np.nan_to_num(np.array([[measured[name] for name in classifier.features]], dtype=np.float64))
    poor = float(classifier.model.predict_proba(row)[0][list(classifier.model.classes_).index(classifier.poor_class)])
    return poor if answer == "poor" else 1 - poor


def explain(classifier, image_bytes: bytes, answer: str) -> dict:
    """The effect of covering each part, in probability points of the answer, and the picture."""
    grey = prepare(image_bytes)
    circle = locate_blastocyst(grey)
    cx, cy, radius = circle
    disc = _disc(grey.shape, cx, cy, radius)
    mean = int(round(float(grey[disc].mean())))
    base = _probability(classifier, grey, circle, answer)
    step = max(1, int(np.ceil(2 * radius / CELLS)))
    effect = np.zeros(grey.shape, dtype=np.float32)
    cells = []
    for row in range(CELLS):
        for column in range(CELLS):
            y0, x0 = cy - radius + row * step, cx - radius + column * step
            y, x = slice(max(0, y0), max(0, min(grey.shape[0], y0 + step))), slice(max(0, x0), max(0, min(grey.shape[1], x0 + step)))
            part = disc[y, x]
            if part.size == 0 or part.mean() < MIN_OVERLAP:
                continue
            covered = grey.copy()
            covered[y, x][part] = mean
            lost = base - _probability(classifier, covered, circle, answer)
            effect[y, x][part] = lost
            cells.append({"row": row, "column": column, "effect": round(lost, 4)})
    strongest = max((c["effect"] for c in cells), default=0.0)
    return {"answer": answer, "probability": round(base, 4), "cells": cells, "grid": CELLS,
            "strongest": round(strongest, 4), "weakest": round(min((c["effect"] for c in cells), default=0.0), 4),
            "image_jpeg": _picture(grey, disc, effect, strongest)}


def _picture(grey: np.ndarray, disc: np.ndarray, effect: np.ndarray, strongest: float) -> bytes:
    """The image with what supported the answer drawn over it, more opaque where covering it costs more."""
    out = cv2.cvtColor(grey, cv2.COLOR_GRAY2BGR).astype(np.float32)
    if strongest > 0:
        share = np.clip(cv2.GaussianBlur(effect, (0, 0), 6) / strongest, 0, 1)[..., None] * disc[..., None]
        out = out * (1 - 0.65 * share) + np.array([30, 90, 235], dtype=np.float32) * (0.65 * share)
    return cv2.imencode(".jpg", np.clip(out, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()
