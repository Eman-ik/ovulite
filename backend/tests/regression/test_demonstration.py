"""Regression: a demonstration's model (DEC-157): named by the server, said on every estimate and ranking, in no monitoring, never the served one."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.models.prediction import Prediction
from app.services import demonstration, matching, model_monitoring, model_verdict

from .test_matching import Model, ask, herd, vet  # noqa: F401  (its fixtures)

FIGURES = {"sample_rows": 1200, "real_rows": 480, "auc_sample": 0.78, "auc_real_later": 0.5}
INPUTS = {"cl_measure_mm": 16.5, "embryo_stage": 7, "heat_day": 7, "fresh_or_frozen": "Fresh", "protocol_name": "CIDR"}
APP = Path(demonstration.__file__).resolve().parents[1]


class Shown(Model):
    """The demonstration's model, with everything an estimate reads."""
    version = "demo-2026-11-26"

    def __init__(self):
        super().__init__(auc=0.78)
        self.metadata = {**self.metadata, "demonstration": dict(FIGURES)}
        self.model_name = demonstration.NAME_PREFIX + "stand-in"

    def predict(self, features, explain=True):
        return {**super().predict(features, explain), "model_name": self.model_name, "model_version": self.version, "confidence_lower": None, "confidence_upper": None,
                "feature_schema_version": "v", "similar_cases": []}


@pytest.fixture
def demo(monkeypatch, tmp_path):
    (tmp_path / "metadata.json").write_text("{}")
    served, shown = Model(auc=0.49), Shown()
    monkeypatch.setattr(matching, "serving_model", lambda: served)
    monkeypatch.setattr(demonstration, "_load", lambda folder: shown)
    monkeypatch.setenv(demonstration.SETTING, str(tmp_path))
    return SimpleNamespace(served=served, shown=shown, folder=tmp_path)


def test_fr11_12_without_the_setting_nothing_is_ranked_and_no_demonstration_exists(demo, monkeypatch):
    monkeypatch.delenv(demonstration.SETTING)
    model, said = matching.ranking()
    assert model is demo.served and said["available"] is False and "demonstration" not in said and demonstration.model() is None


def test_dec_157_the_sentence_says_what_it_is_with_both_scores(demo):
    said = demonstration.statement(demo.shown)
    assert all(x in said for x in ("Demonstration", "demonstration model", "0.78", "0.50", "coin toss", "not evidence"))
    assert "sample" not in said.lower()  # the screen does not say what it was trained on (DEC-177)


def test_dec_157_the_ranking_and_the_page_say_it(demo, client, auth_headers):
    model, said = matching.ranking()
    assert model is demo.shown and said["available"] is True and said["reason"].startswith("Demonstration: ranked by the demonstration model")
    answer = client.get("/matching/status", headers=auth_headers).json()
    assert (answer["available"], answer["demonstration"], answer["reason"]) == (True, True, said["reason"])


def test_dec_157_a_kept_ranking_says_it(demo, client, vet, herd, db_session):  # noqa: F811
    made = ask(client, vet, herd)
    assert made.status_code == 201, made.text
    assert made.json()["limitations"][0].startswith("Demonstration: ranked")
    kept = db_session.query(matching.MatchRecommendation).one()
    assert kept.model_name.startswith("Demonstration: ") and kept.statement.startswith("Demonstration: ")
    assert [r["tag"] for r in made.json()["ranked"]] == ["M-25", "M-20", "M-15"]


def test_dec_157_an_estimate_says_it_first_and_is_experimental(demo, client, vet, db_session):  # noqa: F811
    made = client.post("/predict/pregnancy", headers=vet, json=INPUTS)
    assert made.status_code == 200, made.text
    answer = made.json()
    assert answer["experimental"] is True and answer["evaluation_note"].startswith("Demonstration: estimated by the demonstration model")
    assert answer["plain_language_summary"].startswith("Demonstration: ")
    kept = db_session.query(Prediction).filter(Prediction.prediction_id == answer["prediction_id"]).one()
    assert demonstration.made_by(kept.model_name) and kept.plain_language_summary.startswith("Demonstration: ")
    assert model_verdict.for_version(kept.model_version)["statement"].startswith("Demonstration: ")  # read again later, beside its transfer


def test_dec_157_the_model_information_names_the_demos_setting_not_the_registry(demo):
    from app.api.predictions import _selected_by

    said = _selected_by(demo.shown)
    assert said.startswith(demonstration.SETTING) and demo.shown.version in said and "registry" not in said
    assert "registry" in _selected_by(demo.served) or "OVULITE_PREDICTION_MODEL" in _selected_by(demo.served) or "artifact" in _selected_by(demo.served)


def test_dec_157_no_demonstrations_estimate_counts_in_monitoring(demo):
    used = Prediction(model_name="Demonstration: stand-in", selected_for_case=True, is_retrospective=False, actual_outcome="Pregnant")
    served = Prediction(model_name="LogisticRegression", selected_for_case=True, is_retrospective=False, actual_outcome="Pregnant")
    assert served.counts_in_monitoring and not used.counts_in_monitoring
    assert "counts_in_monitoring" in Path(model_monitoring.__file__).read_text(encoding="utf-8")


@pytest.mark.parametrize("figures", [{}, {"auc_sample": 0.8}, {**FIGURES, "auc_real_later": None}, {**FIGURES, "auc_sample": "good"}, {**FIGURES, "real_rows": True}])
def test_dec_157_a_model_that_does_not_say_what_it_is_is_not_used(demo, figures):
    demo.shown.metadata["demonstration"] = figures
    assert demonstration.model() is None and matching.ranking()[1]["available"] is False


def test_dec_157_a_folder_that_cannot_be_read_is_not_used(demo, monkeypatch):
    def broken(folder):
        raise ValueError("Artifact integrity check failed")
    monkeypatch.setattr(demonstration, "_load", broken)
    assert demonstration.model() is None
    monkeypatch.setenv(demonstration.SETTING, str(demo.folder / "nothing"))
    assert demonstration.model() is None


def test_fr11_12_a_served_model_that_beats_chance_ranks_and_no_demonstration_does(demo):
    demo.served.metadata = Model(auc=0.71).metadata
    model, said = matching.ranking()
    assert model is demo.served and "demonstration" not in said


def test_dec_157_only_the_demo_stack_names_one_and_the_registry_never_does():
    root = APP.parents[1]
    assert "OVULITE_DEMO_MODEL" in (root / "docker-compose.demo.yml").read_text(encoding="utf-8")
    for name in ("docker-compose.yml", "docker-compose.prod.yml", ".github/workflows/test.yml", "scripts/start-qa-app.ps1"):
        assert "OVULITE_DEMO_MODEL" not in (root / name).read_text(encoding="utf-8"), name
    for name in ("services/model_registry.py", "services/retrain_requests.py", "services/training_export.py"):
        assert "demonstration" not in (APP / name).read_text(encoding="utf-8"), name
