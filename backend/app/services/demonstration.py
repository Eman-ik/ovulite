"""A demonstration's pregnancy model, named by its server and said on everything it makes (DEC-157).

The model trained on the programme's records does no better than chance (AIG-8). So that the estimate and the matching ranking can be shown
working, a server may name the folder of a model trained on sample and real records together (OVULITE_DEMO_MODEL; the demo stack, and no
other). It is used only if its own metadata says what it was trained on and how it scored on sample records and on the programme's later
months; every answer it makes begins with that sentence and is experimental, and none counts in monitoring or asks for retraining. It is kept
outside ml/artifacts/, so it is never the served model, in no registry and approved by nobody.
"""
from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

SETTING = "OVULITE_DEMO_MODEL"
FIGURES = ("sample_rows", "real_rows", "auc_sample", "auc_real_later")
NAME_PREFIX = "Demonstration: "

logger = logging.getLogger(__name__)


@lru_cache(maxsize=2)
def _load(folder: str):
    from ml.predict import PregnancyPredictor

    loaded = PregnancyPredictor(version=folder)
    loaded.model_name = NAME_PREFIX + str(loaded.model_name)
    return loaded


def model():
    """The demonstration's model, or None: not named, not there, changed since it was made, or silent about what it is."""
    folder = os.getenv(SETTING, "").strip()
    if not folder or not (Path(folder) / "metadata.json").is_file():
        return None
    try:
        loaded = _load(folder)
        figures = (loaded.metadata or {}).get("demonstration") or {}
        return loaded if all(isinstance(figures.get(k), (int, float)) and not isinstance(figures.get(k), bool) for k in FIGURES) else None
    except Exception:
        logger.exception("The demonstration model could not be loaded")
        return None


def is_one(of) -> bool:
    return bool(((getattr(of, "metadata", None) or {}).get("demonstration") or {}))


def statement(of, what: str = "Estimated") -> str:
    d = of.metadata["demonstration"]
    # The screen does not say what the model was trained on (owner, 10 December 2026, DEC-177): the programme says so
    # itself when it shows the system. Its two scores and what they mean stay.
    return (f"Demonstration: {what.lower()} by the demonstration model. It scores {d['auc_sample']:.2f} on records it had not seen "
            f"and {d['auc_real_later']:.2f} on the programme's later months, where 0.50 is a coin toss. It shows how "
            "this works; it is not evidence about real cows.")


def verdict(of) -> dict:
    """The same shape as `model_verdict.verdict`, for what this model makes."""
    from app.services.model_verdict import band_note

    return {"experimental": True, "statement": statement(of), "roc_auc": of.metadata["demonstration"]["auc_real_later"],
            "holdout_n": of.metadata["demonstration"].get("n_real_later"), "band_note": band_note(of.metadata)}


def made_by(model_name: Optional[str]) -> bool:
    """Whether a stored estimate was made by a demonstration's model."""
    return bool(model_name) and model_name.startswith(NAME_PREFIX)
