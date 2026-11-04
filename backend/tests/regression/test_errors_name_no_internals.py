"""Regression: error responses carried exception text, and with it server paths and connection details (SEC-18).

/grade/model-info showed an absolute path to anyone signed in. The text now stays in the server log.
"""
import asyncio
import io
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from PIL import Image

from app.api import auth as auth_api
from app.api import grading, health, qc

SECRET = r"C:\Users\someone\ovulite\ml\artifacts\model.joblib at db-host:5432 password=hunter2"


def raises(error):
    def boom(*_args, **_kwargs):
        raise error
    return boom


def image() -> dict:
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(buffer, format="PNG")
    return {"image": ("embryo.png", buffer.getvalue(), "image/png")}


def assert_clean(text: str) -> None:
    for leaked in ("C:\\", "Users", "joblib", "db-host", "hunter2"):
        assert leaked not in text


@pytest.mark.parametrize("error,reason", [
    (FileNotFoundError(SECRET), "no trained model is installed"),
    (ImportError(SECRET), "its software dependencies are not installed"),
])
def test_grading_model_info_says_why_without_the_path(client, auth_headers, monkeypatch, error, reason):
    monkeypatch.setattr(grading, "_get_tabular_classifier", raises(error))
    response = client.get("/grade/model-info", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["trained"] is False
    assert reason in response.json()["model_type"]
    assert_clean(response.text)


@pytest.mark.parametrize("path,loader", [
    ("/grade/embryo", "_get_tabular_classifier"),
    ("/grade/embryo-with-heatmap", "_get_grade_classifier"),
    ("/grade/similar-cases", "_get_similarity_index"),
])
@pytest.mark.parametrize("error,status", [
    (FileNotFoundError(SECRET), 503),
    (ImportError(SECRET), 503),
    (RuntimeError(SECRET), 500),
])
def test_grading_errors_name_no_internals(client, auth_headers, monkeypatch, path, loader, error, status):
    monkeypatch.setattr(grading, loader, raises(error))
    response = client.post(path, headers=auth_headers, files=image())
    assert response.status_code == status
    assert_clean(response.text)


@pytest.mark.parametrize("error", [FileNotFoundError(SECRET), RuntimeError(SECRET)])
def test_prediction_model_errors_name_no_internals(client, auth_headers, monkeypatch, error):
    monkeypatch.setattr("ml.predict.get_predictor", raises(error))
    response = client.get("/predict/model-info", headers=auth_headers)
    assert response.status_code == 503
    assert "not available" in response.json()["detail"]
    assert_clean(response.text)


def test_a_failing_prediction_names_no_internals(client, auth_headers, monkeypatch):
    predictor = SimpleNamespace(predict=raises(RuntimeError(SECRET)))
    monkeypatch.setattr("ml.predict.get_predictor", lambda: predictor)
    response = client.post("/predict/pregnancy", headers=auth_headers,
                           json={"cl_measure_mm": 18, "embryo_stage": 7, "embryo_grade": 1, "protocol_name": "CIDR"})
    assert response.status_code == 500
    assert_clean(response.text)


def test_quality_control_errors_name_no_internals(db_session, monkeypatch):
    monkeypatch.setattr("app.services.qc_data.run_organization_qc", raises(RuntimeError(SECRET)))
    with pytest.raises(HTTPException) as refused:
        qc._organization_qc(db_session, SimpleNamespace(organization_id=1))
    assert refused.value.status_code == 503
    assert_clean(refused.value.detail)


def test_the_database_health_check_names_no_internals():
    session = SimpleNamespace(execute=raises(RuntimeError(SECRET)))
    with pytest.raises(HTTPException) as refused:
        asyncio.run(health.health_check_db(db=session, _current_user=None))
    assert refused.value.status_code == 503
    assert_clean(refused.value.detail)


def test_a_refused_google_token_names_no_internals(client, monkeypatch):
    monkeypatch.setattr(auth_api, "GOOGLE_CLIENT_ID", "configured")
    monkeypatch.setattr(auth_api.google_id_token, "verify_oauth2_token", raises(ValueError(SECRET)))
    response = client.post("/auth/google", json={"token": "anything"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid Google token"
