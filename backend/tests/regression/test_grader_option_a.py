"""Regression: the embryo grader's option A, poor against usable (demo critical path step 14, DEC-107; SRS FR6.4,
FR6.5, FR6.8, FR6.10, AIG-2, AIG-5, AIG-8; migration 036).

The real model lives in ml/artifacts/ (not in git) and needs the published images, so these tests build a small model
of the same shape in a temporary folder: they check the contract, not the accuracy, which is the model's own recorded
test (docs/dataset/external/rocha2017_bovine_blastocyst/evaluation_2026-11-18_option_a/).
"""
import hashlib
import io
import json

import joblib
import numpy as np
import pytest
from PIL import Image
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sqlalchemy.exc import IntegrityError

import ml.grading.option_a as option_a
from app.api import grading
from app.models.embryo import Embryo
from app.models.embryo_ai_assessment import EmbryoAIAssessment
from ml.grading.morphometrics import FEATURE_NAMES

LOCKED = {"correct": 61, "n": 72, "accuracy": 61 / 72, "wilson_95": [0.7468, 0.9125], "poor_found": 23, "poor_n": 29,
          "usable_found": 38, "usable_n": 43, "always_usable": 0.5972, "beats_always_usable": True,
          "low_confidence_correct": 8, "low_confidence_n": 15}


def _bundle(folder, tamper=False):
    """A small poor-or-usable model on 36 measurements, with metadata like the trainer writes."""
    rng = np.random.default_rng(0)
    X = rng.normal(size=(80, len(FEATURE_NAMES)))
    y = (X[:, 0] > 0).astype(int)  # 1 = poor
    model = make_pipeline(StandardScaler(), SVC(probability=True, random_state=0)).fit(X, y)
    joblib.dump({"model": model, "kind": "binary", "features": list(FEATURE_NAMES), "poor_class": 1},
                folder / "model.joblib")
    digest = hashlib.sha256((folder / "model.joblib").read_bytes()).hexdigest()
    metadata = {"trained_at": "2026-11-18T11:22:09Z", "model_sha256": "0" * 64 if tamper else digest,
                "chosen": "b. SVM C=1 trained for poor against usable", "low_confidence_below": 0.6, "fitted_on": 407,
                "locked": LOCKED, "three_grade_locked": {"correct": 46, "n": 72, "wilson_95": [0.5235, 0.7402]},
                "locked_history": "read once on 5 November and once for this model",
                "data": {"source": "Rocha et al. 2017", "species": "Bos indicus", "images": 479,
                         "label": "the majority grade of three embryologists"}}
    (folder / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    return option_a.PoorUsableClassifier(folder) if not tamper else None


def _measured(value):
    """Measurements that put an image clearly on one side (value > 0: poor) or near the line (value 0)."""
    return lambda image_bytes: {name: (value if i == 0 else 0.0) for i, name in enumerate(FEATURE_NAMES)}


def _jpeg():
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), (120, 120, 120)).save(buffer, "JPEG")
    return {"image": ("embryo.jpg", buffer.getvalue(), "image/jpeg")}


@pytest.fixture
def installed(tmp_path, monkeypatch):
    classifier = _bundle(tmp_path)
    monkeypatch.setattr(grading, "_get_option_a", lambda: classifier)
    return classifier


def test_fr6_4_the_answer_is_poor_or_usable_with_its_probabilities(installed, monkeypatch):
    monkeypatch.setattr(option_a, "extract_features_from_bytes", _measured(3.0))
    poor = installed.predict(b"image")
    assert poor["answer"] == "poor" and poor["answer_label"] == "Poor (grade 3)" and not poor["low_confidence"]
    assert sum(p["probability"] for p in poor["probabilities"]) == pytest.approx(1, abs=1e-3)
    monkeypatch.setattr(option_a, "extract_features_from_bytes", _measured(-3.0))
    assert installed.predict(b"image")["answer"] == "usable"


def test_fr6_4_an_answer_near_the_line_is_marked_low_confidence(installed, monkeypatch):
    flagged = []
    for value in np.linspace(-2, 2, 81):  # across the model's line
        monkeypatch.setattr(option_a, "extract_features_from_bytes", _measured(float(value)))
        answer = installed.predict(b"image")
        assert answer["low_confidence"] is (answer["probability"] < 0.6)
        flagged.append(answer["low_confidence"])
    assert any(flagged) and not all(flagged)


def test_aig_5_a_model_file_that_is_not_the_one_tested_is_refused(tmp_path, client, auth_headers, monkeypatch):
    _bundle(tmp_path, tamper=True)
    with pytest.raises(option_a.ModelMismatch):
        option_a.PoorUsableClassifier(tmp_path)

    def mismatched():
        raise option_a.ModelMismatch("checksum")
    monkeypatch.setattr(grading, "_get_option_a", mismatched)
    info = client.get("/grade/model-info", headers=auth_headers).json()
    assert info["trained"] is False and "does not match its recorded evaluation" in info["model_type"]
    assert client.post("/grade/embryo", headers=auth_headers, files=_jpeg()).status_code == 503


def test_fr6_10_the_screen_gets_what_the_model_was_trained_and_tested_on(installed, client, auth_headers):
    info = client.get("/grade/model-info", headers=auth_headers).json()
    assert info["trained"] is True and info["n_test_cases"] == 72
    assert info["question"].startswith("Poor (grade 3) against usable")
    evaluation = info["evaluation"]
    assert (evaluation["tested_correct"], evaluation["tested_n"], evaluation["species"]) == (61, 72, "Bos indicus")
    assert evaluation["three_grade_correct"] == 46 and evaluation["beats_always_usable"] is True
    assert "sha256:" in info["timestamp"]  # the version names the model file's content (AIG-5)


def test_aig_2_each_answer_carries_its_models_own_figures(installed, client, auth_headers, monkeypatch):
    monkeypatch.setattr(option_a, "extract_features_from_bytes", _measured(3.0))
    body = client.post("/grade/embryo", headers=auth_headers, files=_jpeg()).json()
    assert body["answer"] == "poor" and body["model_type"] == "option_a_poor_vs_usable"
    caveats = " ".join(body["caveats"])
    assert "61 right (85%, 95% range 75% to 91%)" in caveats and "always answering usable would have been right 60%" in caveats
    assert "46 of 72" in caveats and "Bos indicus" in caveats and "Decision support, not a diagnosis" in caveats
    assert "vet team to confirm" in caveats  # OI-19


def test_fr6_5_fr6_8_an_answer_is_recorded_beside_the_embryologists_grade(installed, client, auth_headers, db_session,
                                                                          admin_org_id, monkeypatch):
    embryos = {grade: Embryo(organization_id=admin_org_id, grade=grade, stage=7, status="Discarded" if grade is None else "In Culture") for grade in (1, 3, None)}
    db_session.add_all(embryos.values())
    db_session.flush()
    monkeypatch.setattr(option_a, "extract_features_from_bytes", _measured(3.0))  # poor
    for grade, embryo in embryos.items():
        saved = client.post(f"/grade/embryo/{embryo.embryo_id}", headers=auth_headers, files=_jpeg())
        if grade is None:  # degenerated: outside what the grader can assess, nothing kept (FR6.16, test_grader_scope.py)
            assert saved.status_code == 422 and saved.json()["detail"]["code"] == "outside_model"
            assert client.get(f"/grade/embryo/{embryo.embryo_id}/assessments",
                              headers=auth_headers).json()["ai_assessments"] == []
            continue
        assert saved.status_code == 200, saved.text
        assert saved.json()["answer"] == "poor" and saved.json()["predicted_grade"] is None
        compared = client.get(f"/grade/embryo/{embryo.embryo_id}/assessments", headers=auth_headers).json()
        assert compared["latest_ai_answer"] == "poor" and compared["manual_grade"] == grade
        assert compared["agrees"] is {1: False, 3: True}[grade]
    db_session.expire_all()
    assert [db_session.get(Embryo, e.embryo_id).grade for e in embryos.values()] == [1, 3, None]  # never written


@pytest.mark.parametrize("grade, answer", [(2, "poor"), (None, None), (None, "excellent")])
def test_migration_036_an_assessment_holds_a_grade_or_an_answer(db_session, admin_org_id, grade, answer):
    db_session.add(EmbryoAIAssessment(organization_id=admin_org_id, model_name="m", model_version="v",
                                      predicted_grade=grade, answer=answer, confidence=0.7))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_the_trainer_will_not_read_the_locked_images_twice(tmp_path, monkeypatch):
    import ml.grading.train_option_a as trainer

    (tmp_path / "results.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(trainer, "EVIDENCE_DIR", tmp_path)
    monkeypatch.setattr("sys.argv", ["train_option_a"])
    with pytest.raises(SystemExit) as stopped:
        trainer.main()
    assert "a repeat of the test" in str(stopped.value)
