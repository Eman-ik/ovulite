"""Contract for embryo grading.

The central requirement is separation: AI output is recorded beside the
embryologist's grade and never over it. Everything else here guards the edges of
an endpoint that takes an uploaded file, which is the part most likely to be fed
something unexpected.

None of these assert the model is accurate: its figures are its own recorded test
(ml/artifacts/grading/option_a_v1/metadata.json), returned with every answer. Since
DEC-107 step 14 the grader answers poor (grade 3) or usable (grade 1 or 2), option A.
"""

import hashlib
import io as _io
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from PIL import Image


def _jpeg(width=640, height=512, colour=(120, 120, 120)) -> bytes:
    buffer = _io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, "JPEG")
    return buffer.getvalue()


def _blastocyst_image() -> bytes:
    """A real graded image, so the happy path exercises a real measurement."""
    from ml.grading.config import IMAGE_DIR

    path = IMAGE_DIR / "blq3.jpg"
    if not path.exists():
        pytest.skip("Rocha images not extracted in this environment")
    return path.read_bytes()


@pytest.fixture
def embryo_id(client: TestClient, auth_headers, db_session, admin_org_id) -> int:
    from app.models.embryo import Embryo

    embryo = Embryo(organization_id=admin_org_id, grade=1, stage=7, fresh_or_frozen="Fresh")
    db_session.add(embryo)
    db_session.commit()
    db_session.refresh(embryo)
    return embryo.embryo_id


# ── Upload validation ─────────────────────────────────────────────────────

class TestImageValidation:
    def test_empty_file_rejected(self, client: TestClient, auth_headers):
        response = client.post(
            "/grade/embryo", headers=auth_headers,
            files={"image": ("empty.jpg", b"", "image/jpeg")},
        )
        assert response.status_code == 400

    def test_non_image_rejected(self, client: TestClient, auth_headers):
        response = client.post(
            "/grade/embryo", headers=auth_headers,
            files={"image": ("notes.txt", b"this is not an image at all", "text/plain")},
        )
        assert response.status_code == 400

    def test_oversized_image_rejected(self, client: TestClient, auth_headers):
        from app.api.grading import _MAX_IMAGE_BYTES

        oversized = b"\xff\xd8\xff" + b"\x00" * (_MAX_IMAGE_BYTES + 1)
        response = client.post(
            "/grade/embryo", headers=auth_headers,
            files={"image": ("huge.jpg", oversized, "image/jpeg")},
        )
        assert response.status_code == 413  # SEC-8 (Phase 4b): "too large" is 413, refused before it is decoded
        assert "too large" in response.json()["detail"].lower()

    def test_image_without_a_blastocyst_is_refused_with_a_reason(
        self, client: TestClient, auth_headers
    ):
        """A blank frame must not come back as a confident grade."""
        response = client.post(
            "/grade/embryo", headers=auth_headers,
            files={"image": ("blank.jpg", _jpeg(colour=(255, 255, 255)), "image/jpeg")},
        )
        if response.status_code == 503:
            pytest.skip("grading model unavailable")
        assert response.status_code == 422
        assert "blastocyst" in response.json()["detail"].lower()


# ── Output shape ──────────────────────────────────────────────────────────

class TestGradeOutput:
    @pytest.fixture
    def graded(self, client: TestClient, auth_headers):
        response = client.post(
            "/grade/embryo", headers=auth_headers,
            files={"image": ("blq3.jpg", _blastocyst_image(), "image/jpeg")},
        )
        if response.status_code == 503:
            pytest.skip("grading model unavailable")
        assert response.status_code == 200, response.text
        return response.json()

    def test_answer_is_poor_or_usable(self, graded):
        assert graded["answer"] in ("poor", "usable") and graded["answer_label"]
        assert {p["answer"] for p in graded["probabilities"]} == {"poor", "usable"}

    def test_probabilities_sum_to_one(self, graded):
        total = sum(p["probability"] for p in graded["probabilities"])
        assert total == pytest.approx(1.0, abs=1e-6)

    def test_confidence_is_the_largest_probability(self, graded):
        assert graded["probability"] == pytest.approx(
            max(p["probability"] for p in graded["probabilities"]), abs=1e-6
        )

    def test_names_the_model_that_produced_it(self, graded):
        assert graded["model_type"] == "option_a_poor_vs_usable"
        assert graded["model_version"]

    def test_its_heatmap_comes_from_the_model_that_answered(self, client, auth_headers, graded):
        """SRS FR6.7 (Phase 7g): the regions behind this kept answer, from this model and this very image."""
        assert graded["heatmap_available"] is True
        made = client.post("/grade/embryo/heatmap", headers=auth_headers, data={"assessment_id": str(graded["assessment_id"])},
                           files={"image": ("blq3.jpg", _blastocyst_image(), "image/jpeg")})
        assert made.status_code == 200, made.text
        body = made.json()
        assert body["answer"] == graded["answer"] and body["model_version"] == graded["model_version"]
        assert body["probability"] == pytest.approx(graded["probability"], abs=1e-3) and body["cells"] > 20

    def test_caveats_frame_it_as_experimental_decision_support(self, graded):
        joined = " ".join(graded["caveats"]).lower()
        assert "decision support" in joined
        assert "not a diagnosis" in joined or "not ground truth" in joined
        # The recorded test travels with every answer, and says what the images were (FR6.10, AIG-2).
        assert f"{graded['evaluation']['tested_correct']} right" in joined
        assert "bos indicus" in joined and "always answering usable" in joined


# ── Separation of AI and manual assessment ────────────────────────────────

class TestManualAndAIStaySeparate:
    def test_recording_an_assessment_never_touches_the_manual_grade(
        self, client: TestClient, auth_headers, db_session, embryo_id
    ):
        """The requirement this whole table exists for."""
        from app.models.embryo import Embryo

        before = db_session.get(Embryo, embryo_id).grade
        response = client.post(
            f"/grade/embryo/{embryo_id}", headers=auth_headers,
            files={"image": ("blq3.jpg", _blastocyst_image(), "image/jpeg")},
        )
        if response.status_code == 503:
            pytest.skip("grading model unavailable")
        assert response.status_code == 200, response.text

        db_session.expire_all()
        assert db_session.get(Embryo, embryo_id).grade == before

    def test_assessment_is_persisted_with_its_provenance(
        self, client: TestClient, auth_headers, embryo_id
    ):
        image = _blastocyst_image()
        response = client.post(
            f"/grade/embryo/{embryo_id}", headers=auth_headers,
            files={"image": ("blq3.jpg", image, "image/jpeg")},
        )
        if response.status_code == 503:
            pytest.skip("grading model unavailable")
        body = response.json()
        assert body["embryo_id"] == embryo_id
        assert body["model_version"]
        assert body["image_sha256"] == hashlib.sha256(image).hexdigest()

    def test_assessments_accumulate_rather_than_overwrite(
        self, client: TestClient, auth_headers, embryo_id
    ):
        """Re-grading must leave the earlier assessment readable.

        Overwriting would erase which model said what, which is the only reason
        to store the model version at all.
        """
        image = _blastocyst_image()
        for _ in range(2):
            response = client.post(
                f"/grade/embryo/{embryo_id}", headers=auth_headers,
                files={"image": ("blq3.jpg", image, "image/jpeg")},
            )
            if response.status_code == 503:
                pytest.skip("grading model unavailable")

        body = client.get(f"/grade/embryo/{embryo_id}/assessments", headers=auth_headers).json()
        assert len(body["ai_assessments"]) == 2

    def test_comparison_reports_both_without_reconciling_them(
        self, client: TestClient, auth_headers, db_session, embryo_id
    ):
        from app.models.embryo_ai_assessment import EmbryoAIAssessment
        from app.models.embryo import Embryo
        from app.models.embryo_image import EmbryoImage
        from app.models.user import User

        organization_id = db_session.get(Embryo, embryo_id).organization_id
        # Every grading result names its image, user and time (FR6.9, migration 043).
        image = EmbryoImage(organization_id=organization_id, embryo_id=embryo_id, file_path="uploads/x.jpg",
                            file_hash="0" * 64)
        db_session.add(image)
        db_session.flush()
        db_session.add(
            EmbryoAIAssessment(
                organization_id=organization_id, embryo_id=embryo_id,
                model_name="test", model_version="v0",
                predicted_grade=3, confidence=Decimal("0.6100"), image_sha256="0" * 64, image_id=image.image_id,
                assessed_by_user_id=db_session.query(User).filter_by(username="admin").one().user_id,
            )
        )
        db_session.commit()

        body = client.get(f"/grade/embryo/{embryo_id}/assessments", headers=auth_headers).json()
        assert body["manual_grade"] == 1      # the embryologist's, untouched
        assert body["latest_ai_grade"] == 3   # the model's, disagreeing
        assert body["agrees"] is False        # surfaced, not resolved

    def test_grading_a_missing_embryo_is_refused(self, client: TestClient, auth_headers):
        response = client.post(
            "/grade/embryo/999999", headers=auth_headers,
            files={"image": ("blq3.jpg", _blastocyst_image(), "image/jpeg")},
        )
        assert response.status_code == 404


# ── Access control ────────────────────────────────────────────────────────

class TestAccessControl:
    def test_anonymous_cannot_grade(self, client: TestClient):
        assert client.post(
            "/grade/embryo", files={"image": ("a.jpg", _jpeg(), "image/jpeg")}
        ).status_code == 401

    def test_model_info_describes_the_served_grader(self, client: TestClient, auth_headers):
        body = client.get("/grade/model-info", headers=auth_headers).json()
        # The poor-or-usable grader (option A, DEC-107 step 14), installed or not: never another model.
        assert "poor" in body["model_type"]
        assert "simclr" not in body["model_type"].lower(), (
            "model-info is describing the similarity index, not the grader"
        )
