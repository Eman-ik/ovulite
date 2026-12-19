"""Every grading result keeps its model version, its image, the user and the time (SRS FR6.9; Phase 2 step 28).

Before: the grading page's answer was kept nowhere unless an embryo was named; a kept one pointed at its image only by a
SHA-256, the image itself not stored; the upload route never recorded its image (no organization; the failed insert
hidden behind image_id 0). The installed model is replaced here by a stand-in answer, so these run where no grader is
installed (CI) too: what is tested is what is kept, not the answer.
"""
import hashlib
import io
import os
from decimal import Decimal
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy.exc import IntegrityError

from app.models.embryo import Embryo
from app.models.embryo_ai_assessment import EmbryoAIAssessment
from app.models.embryo_image import EmbryoImage

EVALUATION = {
    "question": "poor_vs_usable", "tested_correct": 61, "tested_n": 72, "tested_accuracy": 0.847,
    "tested_interval": [0.747, 0.912], "always_usable": 0.597, "beats_always_usable": True, "poor_found": 1,
    "poor_n": 1, "usable_found": 1, "usable_n": 1, "low_confidence_below": 0.6, "low_confidence_correct": 1,
    "low_confidence_n": 1, "three_grade_correct": 1, "three_grade_n": 1, "three_grade_interval": [0.1, 0.9],
    "trained_on": "stand-in", "species": "Bos indicus", "label_source": "stand-in", "images": 1, "fitted_on": 1,
    "chosen": "1. stand-in", "locked_history": "stand-in", "trained_at": "2026-11-21"}


class StandIn:
    version = "stand-in-v1"

    def evaluation(self):
        return EVALUATION


ANSWER = {"answer": "usable", "answer_label": "Usable (grade 1 or 2)", "probability": 0.81,
          "probabilities": [{"answer": "usable", "label": "Usable", "probability": 0.81},
                            {"answer": "poor", "label": "Poor", "probability": 0.19}],
          "low_confidence": False, "features": {"area": 1.0}}


@pytest.fixture
def stand_in(monkeypatch):
    monkeypatch.setattr("app.api.grading._answer", lambda image_bytes: (StandIn(), dict(ANSWER)))


def _png(colour=(90, 120, 150)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), colour).save(buffer, "PNG")
    return buffer.getvalue()


def _embryo(db, organization_id) -> int:
    embryo = Embryo(organization_id=organization_id, grade=1, stage=7, fresh_or_frozen="Fresh")
    db.add(embryo)
    db.commit()
    return embryo.embryo_id


def test_an_answer_with_no_embryo_named_is_kept_with_its_image_user_and_time(client, auth_headers, db_session,
                                                                             stand_in):
    image = _png()
    response = client.post("/grade/embryo", headers=auth_headers, files={"image": ("e.png", image, "image/png")})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["assessment_id"] and body["image_id"] and body["assessed_by"] == "admin" and body["assessed_at"]
    assert body["image_sha256"] == hashlib.sha256(image).hexdigest() and body["embryo_id"] is None
    kept = db_session.get(EmbryoAIAssessment, body["assessment_id"])
    assert kept.model_version == "stand-in-v1" and kept.answer == "usable" and kept.assessed_by.username == "admin"
    assert kept.assessed_at is not None and kept.image_sha256 == hashlib.sha256(image).hexdigest()
    stored = db_session.get(EmbryoImage, kept.image_id)
    assert stored.organization_id == kept.organization_id and stored.embryo_id is None
    copy = Path(os.environ["OVULITE_UPLOADS_DIR"]) / "embryo_images" / f"{stored.file_hash}.jpg"
    assert copy.exists() and hashlib.sha256(copy.read_bytes()).hexdigest() == stored.file_hash
    with Image.open(copy) as opened:
        assert opened.size == (64, 48)


def test_an_answer_for_a_named_embryo_is_kept_on_it_and_shown_with_who_and_which_image(client, auth_headers,
                                                                                       db_session, admin_org_id,
                                                                                       stand_in):
    embryo_id = _embryo(db_session, admin_org_id)
    first = client.post("/grade/embryo", headers=auth_headers, data={"embryo_id": str(embryo_id)},
                        files={"image": ("e.png", _png(), "image/png")}).json()
    second = client.post(f"/grade/embryo/{embryo_id}", headers=auth_headers,
                         files={"image": ("e.png", _png(), "image/png")}).json()
    assert first["embryo_id"] == embryo_id and second["embryo_id"] == embryo_id
    assert first["image_id"] == second["image_id"]  # the same picture is stored once
    comparison = client.get(f"/grade/embryo/{embryo_id}/assessments", headers=auth_headers).json()
    assert len(comparison["ai_assessments"]) == 2 and comparison["manual_grade"] == 1
    for row in comparison["ai_assessments"]:
        assert row["image_id"] == first["image_id"] and row["assessed_by_name"] == "admin"
        assert row["model_version"] == "stand-in-v1" and row["assessed_at"] and row["image_sha256"]
    db_session.expire_all()
    assert db_session.get(Embryo, embryo_id).grade == 1  # the embryologist's grade is never written


def test_the_database_refuses_a_result_without_its_image_or_user(db_session, admin_org_id):
    db_session.add(EmbryoAIAssessment(organization_id=admin_org_id, model_name="m", model_version="v",
                                      answer="poor", confidence=Decimal("0.7"), image_sha256="a" * 64))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_an_uploaded_image_is_recorded_for_its_organization(client, auth_headers, db_session, admin_org_id):
    response = client.post("/grade/upload", headers=auth_headers, files={"image": ("u.png", _png((1, 2, 3)), "image/png")})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["image_id"] > 0 and "uploads/embryo_images" in body["file_path"]
    assert db_session.get(EmbryoImage, body["image_id"]).organization_id == admin_org_id
    missing = client.post("/grade/upload", headers=auth_headers, data={"embryo_id": "999999"},
                          files={"image": ("u.png", _png((1, 2, 3)), "image/png")})
    assert missing.status_code == 404


def test_a_refused_grading_keeps_nothing(client, auth_headers, db_session):
    before = db_session.query(EmbryoAIAssessment).count()
    response = client.post("/grade/embryo", headers=auth_headers, files={"image": ("e.png", _png(), "image/png")})
    assert response.status_code in (422, 503), response.text  # no blastocyst in a plain picture, or no model here
    assert db_session.query(EmbryoAIAssessment).count() == before
