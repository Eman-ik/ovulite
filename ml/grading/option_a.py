"""Serve option A of the embryo grader: an image in, "poor" or "usable" out, with what its own test showed.

The question is poor (grade 3) against usable (grades 1 and 2), as the owner chose for the demo (DEC-107); whether
grades 1 and 2 are both usable is still for the vet team to confirm (SRS OI-19). The model and its recorded evaluation
are written together by ``ml/grading/train_option_a.py`` into ``ml/artifacts/grading/option_a_v1/``; the model file's
SHA-256 must match the one recorded beside its figures, or it is refused, so no figure shown can belong to another
model (SRS AIG-2, AIG-5).

The image is measured by ``ml/grading/morphometrics.py``, the code that measured the training images. The answer's own
probability below the line is shown as low confidence (FR6.4). The line is the model's own (0.60, from its test) unless
the deployment sets OVULITE_GRADER_LOW_CONFIDENCE (Phase 4e); the test measured how often answers below 0.60 were
right, so under another line that figure is not given, never carried over. The answer supports the embryologist; it
never changes the embryo's grade.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
from pathlib import Path

import numpy as np

from .config import PROJECT_ROOT
from .morphometrics import BlastocystNotFound, extract_features_from_bytes

logger = logging.getLogger(__name__)

ARTIFACT_DIR = PROJECT_ROOT / "ml" / "artifacts" / "grading" / "option_a_v1"
LABELS = {"usable": "Usable (grade 1 or 2)", "poor": "Poor (grade 3)"}
LINE_SETTING = "OVULITE_GRADER_LOW_CONFIDENCE"


def low_confidence_line(recorded: float, configured: str | None = None) -> float:
    """SRS FR6.4 (Phase 4e): the line below which an answer is low confidence. The deployment setting when it is a
    number above 0.5 and at most 1 (with two answers, the answer's own probability is never below 0.5); otherwise the
    model's recorded line, and a setting that cannot be used is logged."""
    value = os.getenv(LINE_SETTING) if configured is None else configured
    if not value:
        return recorded
    try:
        line = float(value)
    except ValueError:
        line = None
    if line is None or not 0.5 < line <= 1.0:
        logger.warning("%s=%r is not a number above 0.5 and at most 1; the model's line %s is used", LINE_SETTING, value,
                       recorded)
        return recorded
    return line


class ModelMismatch(ValueError):
    """The model file is not the one its recorded evaluation describes."""


# "Why this answer" (owner, 9 December): the 36 measurements in five parts of the embryo, as morphometrics.py names them.
PARTS = (("whole", "Whole embryo"), ("outer_ring", "Outer ring"), ("trophectoderm", "Trophectoderm"),
         ("inner_cell_mass", "Inner cell mass"), ("clusters", "Cell clusters"))


def part_of(feature: str) -> str:
    """The part a measurement belongs to: ER the whole embryo, RR its outer ring, TE the trophectoderm, ICM and WSN
    (the watershed count inside it) the inner cell mass, DC and LC the dark and light cell clusters."""
    if feature.endswith(" ER"):
        return "whole"
    if feature.endswith(" RR"):
        return "outer_ring"
    if feature.endswith(" TE"):
        return "trophectoderm"
    if feature.endswith(" ICM") or feature == "WSN":
        return "inner_cell_mass"
    if feature.replace("Mean ", "")[:2] in ("DC", "LC"):
        return "clusters"
    raise ValueError(f"No part of the embryo for the measurement {feature!r}")


def explain(model, features: list[str], row: np.ndarray, poor_class) -> list[dict]:
    """How much each part moves this answer: the part's measurements are set to the average of the images the model was
    fitted on (its scaler's mean) and the model asked again. ``points`` is the change in the probability of poor, in
    percentage points: positive pushes toward poor, negative toward usable. It says what the answer rests on, not what is
    wrong with the embryo."""
    average = model.named_steps["standardscaler"].mean_
    poor_at = list(model.classes_).index(poor_class)
    poor = float(model.predict_proba(row)[0][poor_at])
    out = []
    for key, label in PARTS:
        columns = [i for i, name in enumerate(features) if part_of(name) == key]
        moved = row.copy()
        moved[0, columns] = average[columns]
        points = round((poor - float(model.predict_proba(moved)[0][poor_at])) * 100, 1)
        out.append({"key": key, "label": label, "points": points,
                    "toward": "poor" if points >= 0.5 else "usable" if points <= -0.5 else "neither",
                    "measurements": [{"name": features[i], "value": round(float(row[0, i]), 4),
                                      "average": round(float(average[i]), 4)} for i in columns]})
    return sorted(out, key=lambda part: -abs(part["points"]))


class PoorUsableClassifier:
    def __init__(self, artifact_dir: Path = ARTIFACT_DIR):
        import joblib

        model_path, metadata_path = artifact_dir / "model.joblib", artifact_dir / "metadata.json"
        if not model_path.exists() or not metadata_path.exists():
            raise FileNotFoundError(f"No option A grader in {artifact_dir}; train it with python -m ml.grading.train_option_a")
        self.metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
        if digest != self.metadata.get("model_sha256"):
            raise ModelMismatch("The grader's model file does not match its recorded evaluation")
        bundle = joblib.load(model_path)
        self.model, self.kind, self.features = bundle["model"], bundle["kind"], bundle["features"]
        self.poor_class = bundle["poor_class"]
        self.low_confidence_below = low_confidence_line(float(self.metadata["low_confidence_below"]))
        self.version = f"option-a {self.metadata['trained_at']} sha256:{digest[:12]}"

    def predict(self, image_bytes: bytes) -> dict:
        """Answer for one image. Raises BlastocystNotFound when no blastocyst can be located."""
        measured = extract_features_from_bytes(image_bytes)
        row = np.nan_to_num(np.array([[measured[name] for name in self.features]], dtype=np.float64))
        probabilities = self.model.predict_proba(row)[0]
        poor = float(probabilities[list(self.model.classes_).index(self.poor_class)])
        answer = "poor" if poor >= 0.5 else "usable"
        own = poor if answer == "poor" else 1 - poor
        return {
            "answer": answer,
            "answer_label": LABELS[answer],
            "probabilities": [{"answer": "usable", "label": LABELS["usable"], "probability": round(1 - poor, 4)},
                              {"answer": "poor", "label": LABELS["poor"], "probability": round(poor, 4)}],
            "probability": round(own, 4),
            "low_confidence": own < self.low_confidence_below,
            "features": measured,
            "explanation": explain(self.model, self.features, row, self.poor_class),
        }

    def evaluation(self) -> dict:
        """What the recorded test of this very model showed, for the screen (FR6.4, FR6.10, AIG-2, AIG-8)."""
        m, locked, three = self.metadata, self.metadata["locked"], self.metadata["three_grade_locked"]
        measured = self.low_confidence_below == float(m["low_confidence_below"])
        return {
            "question": "Poor (grade 3) against usable (grades 1 and 2)",
            "tested_correct": locked["correct"], "tested_n": locked["n"], "tested_accuracy": locked["accuracy"],
            "tested_interval": locked["wilson_95"], "always_usable": locked["always_usable"],
            "beats_always_usable": locked["beats_always_usable"],
            "poor_found": locked["poor_found"], "poor_n": locked["poor_n"],
            "usable_found": locked["usable_found"], "usable_n": locked["usable_n"],
            # FR6.4: the line in use; the test's figure only where the test measured it (at the model's own line).
            "low_confidence_below": self.low_confidence_below,
            "low_confidence_measured_below": m["low_confidence_below"],
            "low_confidence_correct": locked["low_confidence_correct"] if measured else None,
            "low_confidence_n": locked["low_confidence_n"] if measured else None,
            "three_grade_correct": three["correct"], "three_grade_n": three["n"],
            "three_grade_interval": three["wilson_95"],
            "trained_on": m["data"]["source"], "species": m["data"]["species"], "label_source": m["data"]["label"],
            "images": m["data"]["images"], "fitted_on": m["fitted_on"], "chosen": m["chosen"],
            "locked_history": m["locked_history"], "trained_at": m["trained_at"],
        }


_classifier: PoorUsableClassifier | None = None


def get_option_a_classifier() -> PoorUsableClassifier:
    global _classifier
    if _classifier is None:
        _classifier = PoorUsableClassifier()
    return _classifier


__all__ = ["BlastocystNotFound", "LABELS", "ModelMismatch", "PoorUsableClassifier", "get_option_a_classifier"]
