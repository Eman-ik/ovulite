"""Regression: the pregnancy model's verdict goes with every estimate (SRS AIG-2, AIG-8, FR5.4; demo critical path step
15, DEC-107; app/services/model_verdict.py).

The installed model's recorded test puts it inside the shuffled-label null (ROC-AUC 0.489). Before this step only the
prediction screen said so, and only once its own request for the evaluation had come back: the estimate's answer, its
stored summary and the transfer page's stored estimate carried a percentage and a band with no word of it.
"""
from datetime import date, timedelta
from types import SimpleNamespace

from app.models.et_transfer import ETTransfer
from app.models.prediction import Prediction
from app.services.model_verdict import verdict

from ..et_numbers import next_et_number


def _metadata(auc, version="v-test"):
    return {"version": version, "best_model": "logistic",
            "models": {"logistic": {"name": "LogisticRegression", "holdout_metrics": {"roc_auc": auc}}},
            "split": {"holdout": {"n_samples": 165}}, "risk_band_thresholds": {"low_max": 0.35, "high_min": 0.65}}


AT_CHANCE = _metadata(0.4885)
STUB = {"model_name": "stub", "model_version": "v-test", "probability": 0.095, "probability_percent": 9.5,
        "confidence_lower": None, "confidence_upper": None, "risk_band": "Low", "feature_schema_version": "v1",
        "uncertainty_level": "high", "is_ood": False, "ood_reasons": [], "similar_cases": [],
        "shap_values": {"contributions": [], "base_value": 0}}
INPUTS = {"cl_measure_mm": 18, "embryo_stage": 7, "embryo_grade": 1, "heat_day": 7, "fresh_or_frozen": "Fresh"}


def _installed(monkeypatch, metadata, version="v-test"):
    predictor = SimpleNamespace(predict=lambda features: dict(STUB), metadata=metadata, version=version)
    monkeypatch.setattr("ml.predict.get_predictor", lambda: predictor)


def test_aig_8_a_model_inside_the_chance_null_is_experimental_in_its_own_words():
    judged = verdict(AT_CHANCE)
    assert judged["experimental"] is True
    assert "does not tell pregnancies apart better than chance (ROC-AUC 0.49)" in judged["statement"]
    assert "165 later transfers" in judged["statement"] and "no reason to transfer or not" in judged["statement"]
    assert judged["band_note"].startswith("Low is below 35%, High 65% or more") and "OI-7" in judged["band_note"]
    better = verdict(_metadata(0.72))
    assert better["experimental"] is False and "better than chance (ROC-AUC 0.72)" in better["statement"]
    assert verdict({})["experimental"] is True  # nothing recorded is not a pass


def test_aig_8_every_estimate_carries_the_verdict_and_it_is_stored(client, auth_headers, db_session, monkeypatch):
    _installed(monkeypatch, AT_CHANCE)
    body = client.post("/predict/pregnancy", headers=auth_headers, json=INPUTS).json()
    assert body["experimental"] is True and body["evaluation_note"] == verdict(AT_CHANCE)["statement"]
    assert body["band_note"] == verdict(AT_CHANCE)["band_note"]
    assert body["plain_language_summary"].startswith("Experimental: ")
    stored = db_session.get(Prediction, body["prediction_id"])
    assert stored.plain_language_summary.startswith("Experimental: ")


def test_aig_8_a_model_that_beats_chance_is_not_called_experimental(client, auth_headers, monkeypatch):
    _installed(monkeypatch, _metadata(0.72))
    body = client.post("/predict/pregnancy", headers=auth_headers, json=INPUTS).json()
    assert body["experimental"] is False and not body["plain_language_summary"].startswith("Experimental")


def test_aig_2_the_performance_answer_gives_the_same_sentence(client, auth_headers, monkeypatch):
    _installed(monkeypatch, AT_CHANCE)
    body = client.get("/predict/performance", headers=auth_headers).json()
    assert body["is_better_than_chance"] is False and body["experimental"] is True
    assert body["statement"] == verdict(AT_CHANCE)["statement"] and "OI-7" in body["band_note"]


def test_aig_8_the_transfer_page_says_what_its_stored_estimate_is_worth(client, auth_headers, db_session,
                                                                        admin_org_id, monkeypatch):
    transfer = ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=date.today() - timedelta(days=3))
    db_session.add(transfer)
    db_session.flush()
    db_session.add(Prediction(organization_id=admin_org_id, transfer_id=transfer.transfer_id, model_name="m",
                              model_version="v-test", probability=0.095, risk_band="Low"))
    db_session.flush()

    def stored():
        return client.get(f"/cases/{transfer.transfer_id}", headers=auth_headers).json()["pregnancy_prediction"]

    _installed(monkeypatch, AT_CHANCE)
    assert stored()["experimental"] is True and stored()["evaluation_note"].startswith("Experimental: ")
    _installed(monkeypatch, _metadata(0.4885, version="v-other"), version="v-other")
    assert stored()["experimental"] is None and "not the installed one" in stored()["evaluation_note"]

    def no_model():
        raise FileNotFoundError("no model")
    monkeypatch.setattr("ml.predict.get_predictor", no_model)
    assert stored()["experimental"] is None and "not installed here" in stored()["evaluation_note"]
