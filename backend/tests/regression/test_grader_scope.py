"""SRS FR6.16 (the Must gaps, step 18; DEC-155): an embryo recorded as discarded (a degenerated one is) or not a blastocyst
(IETS stages 1 to 4) is outside what the grader can assess. The server says so and never measures the image, so a dead embryo never
comes back as "poor" (grade 3), and nothing is recorded against it.

Before: any embryo named on the grading page was graded and the answer kept beside it.
"""
import io

import pytest
from fastapi import HTTPException
from PIL import Image

from app.api import grading
from app.models.embryo import Embryo
from app.models.embryo_ai_assessment import EmbryoAIAssessment
from app.services.grader_scope import outside_reason

from .two_organizations import add_organization


def _jpeg():
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), (120, 120, 120)).save(buffer, "JPEG")
    return {"image": ("embryo.jpg", buffer.getvalue(), "image/jpeg")}


@pytest.fixture
def measured(monkeypatch):
    """Records each time the model would measure an image; answers 418 so a test can see it was reached."""
    calls = []

    def reached(image_bytes):
        calls.append(len(image_bytes))
        raise HTTPException(418, "measured")
    monkeypatch.setattr(grading, "_answer", reached)
    return calls


def _embryo(db_session, org, **values):
    embryo = Embryo(organization_id=org, fresh_or_frozen="Fresh", **{"status": "In Culture", **values})
    db_session.add(embryo)
    db_session.flush()
    return embryo


@pytest.mark.parametrize("stage, grade, outside", [
    (3, 1, True), (4, 2, True), (1, None, True),
    (5, 1, False), (7, 3, False), (9, 2, False), (None, None, False), (7, None, False),
])
def test_fr6_16_what_the_grader_can_assess(stage, grade, outside):
    embryo = Embryo(embryo_id=1, stage=stage, grade=grade)
    assert (outside_reason(embryo) is not None) is outside


def test_fr6_16_a_degenerated_embryo_gets_no_answer_and_nothing_is_measured(client, auth_headers, db_session,
                                                                            admin_org_id, measured):
    dead = _embryo(db_session, admin_org_id, stage=7, status="Discarded", discarded_reason="Degenerated")
    response = client.post("/grade/embryo", headers=auth_headers, files=_jpeg(), data={"embryo_id": dead.embryo_id})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "outside_model"
    assert detail["message"].startswith("Outside what the model can assess:") and "recorded as discarded (Degenerated)" in detail["message"]
    assert measured == []


def test_fr6_16_a_morula_named_for_the_record_is_refused_and_nothing_kept(client, auth_headers, db_session,
                                                                          admin_org_id, measured):
    morula = _embryo(db_session, admin_org_id, stage=4, grade=1)
    response = client.post(f"/grade/embryo/{morula.embryo_id}", headers=auth_headers, files=_jpeg())
    assert response.status_code == 422 and "IETS stage 4 (Compact morula)" in response.json()["detail"]["message"]
    assert measured == []
    assert db_session.query(EmbryoAIAssessment).filter_by(embryo_id=morula.embryo_id).count() == 0


def test_fr6_16_a_blastocyst_and_an_image_alone_go_to_the_model(client, auth_headers, db_session, admin_org_id,
                                                                measured):
    blastocyst = _embryo(db_session, admin_org_id, stage=7, grade=2)
    assert client.post("/grade/embryo", headers=auth_headers, files=_jpeg(),
                       data={"embryo_id": blastocyst.embryo_id}).status_code == 418
    assert client.post(f"/grade/embryo/{blastocyst.embryo_id}", headers=auth_headers, files=_jpeg()).status_code == 418
    assert client.post("/grade/embryo", headers=auth_headers, files=_jpeg()).status_code == 418
    assert len(measured) == 3


def test_fr6_16_another_organizations_embryo_is_not_found(client, auth_headers, db_session, measured):
    other = add_organization(db_session, "scope-other")
    theirs = _embryo(db_session, other.organization_id, stage=7, status="Discarded")
    response = client.post("/grade/embryo", headers=auth_headers, files=_jpeg(), data={"embryo_id": theirs.embryo_id})
    assert response.status_code == 404 and measured == []
