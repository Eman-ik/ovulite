"""What the pregnancy model's own recorded test says about it, in words that go with every estimate (SRS AIG-2, AIG-8,
FR5.4; demo critical path step 15, DEC-107).

AIG-8: a model whose holdout performance does not clearly beat chance is described as experimental *wherever its output
appears*. The estimate's answer, its stored summary and the transfer page's stored estimate carry the same verdict,
computed here from the artifact's metadata, never typed by hand (AIG-2). The band's thresholds are the ones saved with
the model, and they are proposed, not agreed (OI-7).
"""
from __future__ import annotations

from typing import Optional

# Upper edge of the shuffled-label null for this dataset's size, measured by permutation in ml/permutation_test.py
# (null 0.501 +/- 0.040). An AUC below it is not evidence of learned signal. The one value the API and dashboard use.
AUC_CHANCE_CEILING = 0.57


def _best_metrics(metadata: dict) -> dict:
    models = metadata.get("models") or {}
    entry = models.get(metadata.get("best_model")) or next(iter(models.values()), {})
    return entry.get("calibrated_metrics") or entry.get("holdout_metrics") or {}


def band_note(metadata: dict) -> str:
    bands = metadata.get("risk_band_thresholds") or {}
    low, high = bands.get("low_max"), bands.get("high_min")
    if low is None or high is None:
        return "The band's thresholds are not recorded with this model."
    return (f"Low is below {low:.0%}, High {high:.0%} or more, Moderate between: the thresholds saved with this model, "
            "proposed and not yet agreed (SRS OI-7).")


def verdict(metadata: Optional[dict]) -> dict:
    """``experimental``, the sentence that goes with every estimate, and the figures it rests on."""
    metadata = metadata or {}
    auc = _best_metrics(metadata).get("roc_auc")
    holdout = ((metadata.get("split") or {}).get("holdout") or {}).get("n_samples")
    tested = f"on {holdout} later transfers" if holdout else "on its holdout"
    if auc is None:
        return {"experimental": True, "roc_auc": None, "holdout_n": holdout, "band_note": band_note(metadata),
                "statement": "Experimental: the model's recorded test gives no ROC-AUC, so how well it tells pregnancies "
                             "apart is not known."}
    if auc < AUC_CHANCE_CEILING:
        return {"experimental": True, "roc_auc": auc, "holdout_n": holdout, "band_note": band_note(metadata),
                "statement": f"Experimental: in its recorded test {tested} the model does not tell pregnancies apart "
                             f"better than chance (ROC-AUC {auc:.2f}). This estimate says nothing reliable about this "
                             "animal and is no reason to transfer or not."}
    return {"experimental": False, "roc_auc": auc, "holdout_n": holdout, "band_note": band_note(metadata),
            "statement": f"In its recorded test {tested} the model tells pregnancies apart better than chance (ROC-AUC "
                         f"{auc:.2f}). Decision support, not a guarantee."}


def for_version(model_version: Optional[str]) -> dict:
    """The verdict for an estimate already stored, when the model that made it is the one installed; otherwise why it
    cannot be given."""
    from app.services import demonstration

    shown = demonstration.model()
    if shown is not None and model_version == shown.version:
        return demonstration.verdict(shown)
    try:
        from ml.predict import get_predictor

        predictor = get_predictor()
    except Exception:
        return {"experimental": None, "statement": "The model that made this estimate is not installed here, so its "
                                                   "recorded test cannot be shown: treat the estimate as unverified."}
    installed = (predictor.metadata or {}).get("version") or getattr(predictor, "version", None)
    if model_version and installed and model_version != installed:
        return {"experimental": None, "statement": f"Made by model {model_version}, not the installed one, so its "
                                                   "recorded test is not on this server: treat the estimate as unverified."}
    return verdict(predictor.metadata)
