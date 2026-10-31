"""Regression: deployment mode failed open, and errors carried SQL, bound values and paths to the caller.

ENVIRONMENT defaulted to development, so a deployment that forgot it signed tokens with a key published in this
repository. It must now be stated, and production refuses missing, published or short signing keys. Unhandled errors
now answer with a generic message and a request id; the engine keeps bound values out of exception text.
"""
import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import engine
from app.middleware import error_handling_middleware

BACKEND = Path(__file__).resolve().parents[2]


def start(**env):
    """Import the security module in a fresh interpreter with exactly these settings."""
    clean = {k: v for k, v in os.environ.items() if k not in ("ENVIRONMENT", "SECRET_KEY")}
    clean.update({k: v for k, v in env.items() if v is not None})
    return subprocess.run([sys.executable, "-c", "import app.auth.security"], cwd=BACKEND, env=clean,
                          capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("environment,secret,reason", [
    (None, None, "ENVIRONMENT must be one of"),
    ("staging", secrets.token_hex(32), "ENVIRONMENT must be one of"),
    ("production", None, "SECRET_KEY is not set"),
    ("production", "ovulite-secret-key", "published in this repository"),
    ("production", "change-me-in-production-use-openssl-rand-hex-32", "published in this repository"),
    ("production", "short-key", "shorter than 32"),
])
def test_unsafe_configuration_refuses_to_start(environment, secret, reason):
    result = start(ENVIRONMENT=environment, SECRET_KEY=secret)
    assert result.returncode != 0
    assert reason in result.stderr


@pytest.mark.parametrize("environment,secret", [
    ("production", secrets.token_hex(32)),
    ("development", None),
    ("test", None),
])
def test_stated_configuration_starts(environment, secret):
    result = start(ENVIRONMENT=environment, SECRET_KEY=secret)
    assert result.returncode == 0, result.stderr


def test_unhandled_errors_do_not_echo_the_exception():
    app = FastAPI()
    app.middleware("http")(error_handling_middleware)

    @app.get("/boom")
    def boom():
        raise RuntimeError("INSERT INTO users ... [parameters: {'password_hash': '$argon2id$...'}] C:\\Users\\x")

    response = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert response.status_code == 500
    for leaked in ("INSERT INTO", "parameters", "argon2", "C:\\"):
        assert leaked not in response.text
    assert "request id" in response.json()["detail"]


def test_the_engine_hides_bound_values_from_exception_text():
    assert engine.hide_parameters is True
