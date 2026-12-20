"""Inference helper — load trained model and predict for new inputs."""

import json
import hashlib
import logging
import os
import re
import threading
from pathlib import Path

import joblib
import numpy as np

from ml.config import ARTIFACTS_DIR, INPUT_LABELS, get_risk_band

logger = logging.getLogger(__name__)


def model_file_of(artifact_dir: Path, metadata: dict) -> tuple[Path, str]:
    """The model file of a version and its SHA-256: the best model's, else any trained one."""
    names = [f"{metadata.get('best_model', 'logistic')}_model.joblib", "logistic_model.joblib", "xgboost_model.joblib",
             "tabpfn_model.joblib"]
    for name in names:
        path = artifact_dir / name
        if path.exists():
            return path, hashlib.sha256(path.read_bytes()).hexdigest()
    raise FileNotFoundError(f"No trained model file found under {artifact_dir}. Expected one of: {', '.join(names[1:])}")


class PregnancyPredictor:
    """Stateful predictor that loads a trained model version and serves predictions."""

    def __init__(self, version: str | None = None):
        """Load model artifacts for the given version (or latest)."""
        if version:
            self.artifact_dir = ARTIFACTS_DIR / version
            self._validate_artifact_dir(self.artifact_dir)
        else:
            self.artifact_dir = self._resolve_latest_valid_artifact_dir()

        self.version = self.artifact_dir.name
        logger.info("Loading model artifacts from %s", self.artifact_dir)

        # Load encoder map
        self.encoder_map = joblib.load(self.artifact_dir / "encoder_map.joblib")

        # Load feature names
        with open(self.artifact_dir / "feature_names.json") as f:
            self.feature_names = json.load(f)

        # Load metadata to find best model
        with open(self.artifact_dir / "metadata.json") as f:
            self.metadata = json.load(f)
        self._verify_manifest()

        best_key = self.metadata.get("best_model", "logistic")
        model_path, digest = model_file_of(self.artifact_dir, self.metadata)
        self.model = joblib.load(model_path)
        # SRS AIG-5 (Phase 4e): every estimate is stored with the SHA-256 of the file that made it.
        self.model_file = model_path.name
        self.model_sha256 = digest
        self.model_name = self.metadata.get("models", {}).get(best_key, {}).get("name", best_key)

        # Load background summary for SHAP
        bg_path = self.artifact_dir / "background_summary.joblib"
        if bg_path.exists():
            self.background = joblib.load(bg_path)
            logger.info("Loaded SHAP background summary from %s", bg_path)
        else:
            self.background = None
            logger.warning("No SHAP background found. Contributions may be zero for this version.")

        logger.info("Loaded model: %s (version: %s)", self.model_name, self.version)

        reference_path = self.artifact_dir / "reference_cases.joblib"
        self.reference_cases = joblib.load(reference_path) if reference_path.exists() else None

    def _verify_manifest(self) -> None:
        path = self.artifact_dir / "manifest.json"
        if not path.exists():
            logger.warning("No artifact manifest found for legacy model %s", self.version)
            return
        manifest = json.loads(path.read_text())
        for name, expected in manifest.get("files", {}).items():
            candidate = self.artifact_dir / name
            actual = hashlib.sha256(candidate.read_bytes()).hexdigest() if candidate.exists() else None
            if actual != expected:
                raise ValueError(f"Artifact integrity check failed for {name}")

    @staticmethod
    def _validate_artifact_dir(path: Path) -> None:
        required = ["encoder_map.joblib", "feature_names.json", "metadata.json"]
        missing = [name for name in required if not (path / name).exists()]
        if missing:
            raise FileNotFoundError(
                f"Model artifact directory is incomplete: {path}. Missing files: {', '.join(missing)}"
            )

    @classmethod
    def _resolve_latest_valid_artifact_dir(cls) -> Path:
        if not ARTIFACTS_DIR.exists():
            raise FileNotFoundError(f"No model artifacts found in {ARTIFACTS_DIR}")

        versions = [p for p in ARTIFACTS_DIR.iterdir() if p.is_dir() and p.name.startswith("v")]
        versions = sorted(versions, key=lambda p: p.stat().st_mtime)
        for candidate in reversed(versions):
            try:
                cls._validate_artifact_dir(candidate)
                return candidate
            except FileNotFoundError:
                continue

        raise FileNotFoundError(
            f"No complete model artifact set found in {ARTIFACTS_DIR}. "
            "Run training to generate versioned artifacts."
        )

    def predict(self, features: dict, explain: bool = True) -> dict:
        """Generate pregnancy prediction for a single transfer.

        Parameters
        ----------
        features : dict with canonical feature names as keys
        explain : False leaves out the explanation and the similar cases, which take most of the time. Matching estimates
            every candidate this way and explains only the shortlist it shows (DEC-203); the estimate is the same.

        Returns
        -------
        dict with probability, risk_band, the explanation and the provenance. confidence_lower and confidence_upper
        are None: no statistically valid interval exists for a single case with this model (SRS FR5.8). The band it
        used to report was the estimate plus or minus fixed noise, the same for every case.
        """
        import pandas as pd

        from ml.config import CATEGORICAL_FEATURES, NUMERIC_FEATURES
        from ml.features import preprocess_for_model

        # Build a single-row DataFrame
        row = {}
        for col in NUMERIC_FEATURES:
            val = features.get(col)
            row[col] = float(val) if val is not None else np.nan
        for col in CATEGORICAL_FEATURES:
            row[col] = features.get(col, "Unknown")

        row["bc_missing"] = 1 if (features.get("bc_score") is None or pd.isna(features.get("bc_score"))) else 0
        row["pregnancy_outcome"] = 0  # dummy, won't be used

        df = pd.DataFrame([row])

        X, _, _, _ = preprocess_for_model(df, fit=False, encoder_map=self.encoder_map)

        # Predict probability
        prob = float(self.model.predict_proba(X)[:, 1][0])

        # Risk band
        band = get_risk_band(prob, self.metadata.get("risk_band_thresholds"))

        # The explanation, per input the case has (SRS FR5.9)
        shap_dict = None
        if explain:
            shap_dict = self._compute_shap_single(X)
            shap_dict["contributions"] = self._by_input(shap_dict.get("contributions", []), features)

        ood_reasons = self._ood_reasons(X, features)
        return {
            "probability": round(prob, 4),
            "confidence_lower": None,
            "confidence_upper": None,
            "risk_band": band,
            "probability_percent": round(prob * 100, 1),
            "uncertainty_level": "Not quantified",
            "uncertainty_note": (
                "The uncertainty of this estimate cannot be quantified: no statistically valid interval is computed "
                "for a single case with this model."
            ),
            "is_ood": bool(ood_reasons),
            "ood_reasons": ood_reasons,
            "similar_cases": self._similar_cases(X) if explain else [],
            "feature_schema_version": self.metadata.get("feature_schema_version", "unknown"),
            "model_name": self.model_name,
            "model_version": self.version,
            "shap_values": shap_dict,
        }

    @staticmethod
    def _by_input(contributions, features: dict) -> list[dict]:
        """Contributions summed per model input, for the inputs this case has, with this case's values (SRS FR5.9).

        The model sees one column per category ("fresh_or_frozen__Frozen") and a flag for a missing body condition
        score. A case's explanation used to list those columns, so a Fresh embryo's named "Frozen" and a case with no
        technician named one. The columns of one input are summed into that input; inputs the case does not have (not
        entered, so the model used its training default) are left out.
        """
        totals: dict[str, float] = {}
        for name, value in contributions:
            base = name.split("__", 1)[0]
            base = "bc_score" if base == "bc_missing" else base
            totals[base] = totals.get(base, 0.0) + float(value)
        rows = []
        for base, total in totals.items():
            value = features.get(base)
            if value is None or (isinstance(value, str) and value.strip() in ("", "Unknown")):
                continue
            if isinstance(value, float) and value != value:  # NaN
                continue
            shown = str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)
            rows.append({"feature": base, "case_value": shown, "value": round(total, 6)})
        return sorted(rows, key=lambda row: abs(row["value"]), reverse=True)

    def _ood_reasons(self, X: np.ndarray, features: dict) -> list[str]:
        """Why this case is unlike the training cases, in people's words (SRS FR5.7, AIG-6)."""
        reasons = []
        if self.reference_cases is not None:
            ref = np.asarray(self.reference_cases["X"], dtype=float)
            lower, upper = np.percentile(ref, [1, 99], axis=0)
            unusual = np.flatnonzero((X[0] < lower) | (X[0] > upper))
            # In people's words (DEC-107 step 16): it read "bc_missing is outside the training reference range".
            reasons.extend(_unusual_reason(self.feature_names[i], features) for i in unusual[:5])
        for name in ("cl_side", "fresh_or_frozen", "semen_type", "protocol_name", "technician_name", "donor_breed"):
            raw = features.get(name)
            if raw is None or str(raw).strip() in ("", "Unknown"):
                continue  # not entered: a missing input, listed as such, not an unseen category (it read "None")
            value = str(raw)
            known = self.encoder_map.get(f"{name}_categories", [])
            if value not in known:
                reasons.append(f"{_label(name)} {value} does not appear in the training cases")
        return reasons

    def _similar_cases(self, X: np.ndarray, limit: int = 5) -> list[dict]:
        if self.reference_cases is None:
            return []
        ref = np.asarray(self.reference_cases["X"], dtype=float)
        scale = np.std(ref, axis=0)
        scale[scale == 0] = 1.0
        distance = np.sqrt(np.mean(((ref - X[0]) / scale) ** 2, axis=1))
        cases = []
        for index in np.argsort(distance)[:limit]:
            row = self.reference_cases["rows"][int(index)]
            cases.append({"transfer_reference": row["et_number"], "et_date": row["et_date"], "outcome": int(self.reference_cases["y"][index]), "distance": round(float(distance[index]), 4)})
        return cases

    def _compute_shap_single(self, X: np.ndarray) -> dict:
        """Compute SHAP contribution for a single prediction."""
        # The deployed calibrated logistic model already provides a stable,
        # validated linear explanation surrogate. Using its coefficients keeps
        # online inference fast; generic permutation SHAP takes 20-30 seconds
        # per request on the supported farm hardware.
        calibrated = getattr(self.model, "calibrated_classifiers_", None)
        if calibrated:
            coefficient_rows = []
            for classifier in calibrated:
                estimator = getattr(classifier, "estimator", None)
                if estimator is not None and hasattr(estimator, "coef_"):
                    coefficient_rows.append(np.asarray(estimator.coef_[0], dtype=float))
            if coefficient_rows:
                coefficients = np.mean(coefficient_rows, axis=0)
                center = np.mean(self.background, axis=0) if self.background is not None else np.zeros(X.shape[1])
                values = coefficients * (X[0] - center)
                return {
                    "base_value": float(self.model.predict_proba(center.reshape(1, -1))[0, 1]),
                    "contributions": list(zip(self.feature_names, values.tolist())),
                    "method": "calibrated_linear_surrogate",
                    "is_true_shap": False,
                    "is_exact": False,
                    "method_label": "Linear surrogate (approximate, not SHAP)",
                    "method_explanation": (
                        "Each factor is the calibrated logistic model's coefficients times how far this case's value "
                        "lies from the training average, summed over that input's columns, on the log-odds scale. "
                        "It is an approximation: not a Shapley value, with no interaction terms, and the calibration "
                        "step means the factors do not add up exactly to the probability shown."
                    ),
                }
        try:
            import shap

            # Use saved background if available, otherwise fallback to zero-vector to avoid 0s
            background = self.background
            if background is None:
                background = np.zeros_like(X)

            # Use appropriate explainer
            explainer = shap.Explainer(self.model.predict_proba, background, feature_names=self.feature_names)
            sv = explainer(X)

            if len(sv.shape) == 3:
                vals = sv.values[0, :, 1]
                base_val = float(sv.base_values[0, 1])
            else:
                vals = sv.values[0]
                base_val = float(sv.base_values[0])

            return {
                "base_value": base_val,
                "contributions": list(zip(self.feature_names, vals.tolist())),
                "method": "shap",
                "is_true_shap": True,
                "is_exact": False,
                "method_label": "SHAP (sampled, approximate)",
                "method_explanation": (
                    "Shapley values estimated by the shap library against a background sample of training cases; "
                    "an estimate, summed over each input's columns."
                ),
            }
        except Exception as exc:
            logger.warning("SHAP failed for single prediction: %s", exc)
            return {
                "base_value": 0,
                "contributions": [],
                "method": "unavailable",
                "is_true_shap": False,
                "is_exact": False,
                "method_label": "Unavailable",
                "method_explanation": (
                    "No explanation could be produced for this prediction. The contributions "
                    "list is empty rather than zero-filled, so nothing here should be read as "
                    "a feature having no effect."
                ),
            }


# Module-level singleton (lazy loaded)
_predictor: PregnancyPredictor | None = None
_swap = threading.Lock()


def _label(name: str) -> str:
    """An input's name as people say it, with a capital: "CL size", "Body condition score"."""
    label = INPUT_LABELS.get(name, name.replace("_", " "))
    return label[:1].upper() + label[1:]


def _unusual_reason(feature: str, features: dict) -> str:
    """One model input outside the middle 98% of the training cases, said in words."""
    if feature == "bc_missing":  # whether a body condition score was given: the unusual side is this case's side
        given = features.get("bc_score")
        if given is None or (isinstance(given, str) and given.strip() in ("", "Unknown")):
            return "No body condition score entered, which was rare among the training cases"
        return "A body condition score was entered, which was rare among the training cases"
    if "__" in feature:  # one category of an input, such as donor_breed__Angus
        base, category = feature.split("__", 1)
        return f"{_label(base)} {category} was rare among the training cases"
    raw = features.get(feature)
    if raw is None or (isinstance(raw, str) and raw.strip() in ("", "Unknown")):
        return f"{_label(feature)} not entered: the value used in its place is outside the range of the training cases"
    shown = str(int(raw)) if isinstance(raw, float) and raw.is_integer() else str(raw)
    return f"{_label(feature)} {shown} is outside the range of the training cases"


MODEL_SETTING = "OVULITE_PREDICTION_MODEL"


_registry_says = None  # SRS FR5.23 (Phase 7g): a function naming the version the registry serves


def served_version_from(source) -> None:
    """Let the application's registry say which version is served (None: it says nothing, the latest artifact serves)."""
    global _registry_says
    _registry_says = source


def configured_version() -> str | None:
    """SRS FR5.3, FR5.23: the version the deployment pins (OVULITE_PREDICTION_MODEL), else the one the registry serves,
    else None: the latest complete artifact."""
    return pinned_version() or (_registry_says() if _registry_says is not None else None)


def pinned_version() -> str | None:
    """SRS FR5.3 (Phase 4e): the model version OVULITE_PREDICTION_MODEL names; None when it is not set. A value that is
    not a version folder's name (v...) is refused, so it can never name a path outside ml/artifacts/."""
    value = (os.getenv(MODEL_SETTING) or "").strip()
    if not value:
        return None
    if not re.fullmatch(r"v[A-Za-z0-9_.-]+", value) or ".." in value:
        raise FileNotFoundError(f"{MODEL_SETTING} is not a model version name")
    return value


def get_predictor(version: str | None = None) -> PregnancyPredictor:
    """Get or lazy-load the singleton predictor: the version asked for, else the configured one (FR5.3, FR5.23), else the
    latest complete artifact.

    A swap builds the new model whole and then replaces the old one in one step: a request already running holds the old
    object and finishes with it (FR5.23). If the new one cannot be built, the old one keeps serving nothing new: the error
    is the caller's."""
    global _predictor
    version = version or configured_version()
    current = _predictor
    if current is not None and (not version or current.version == version):
        return current
    with _swap:
        current = _predictor
        if current is None or (version and current.version != version):
            current = PregnancyPredictor(version=version)
            _predictor = current
    return current
