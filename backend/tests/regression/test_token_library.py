"""Regression: what the token check accepts, after the change of token library (SRS SEC-4; DEC-85's own step).

python-jose signed and checked these tokens; it has unfixed CVEs, among them algorithm confusion in its verification.
PyJWT replaces it, with the same HS256 tokens and claims. These tests send the tokens an attacker would try: unsigned
("alg": "none"), signed with another key, signed with another algorithm, expired, and without an expiry. Each is
refused. The ALGORITHM setting, which used to be passed through as given, now accepts only the HMAC algorithms.
"""
import base64
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest

from app.auth.security import ALGORITHM, SECRET_KEY

BACKEND = Path(__file__).resolve().parents[2]


def _b64(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def _me(client, token: str) -> int:
    return client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code


@pytest.fixture
def claims(auth_headers) -> dict:
    """The claims of a real signed-in session, so only the property under test differs."""
    return jwt.decode(auth_headers["Authorization"].split()[1], options={"verify_signature": False})


def test_the_real_token_is_accepted(client, auth_headers):
    assert client.get("/auth/me", headers=auth_headers).status_code == 200


def test_an_unsigned_token_is_refused(client, claims):
    assert _me(client, f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64(claims)}.") == 401


def test_another_key_or_another_algorithm_is_refused(client, claims):
    assert _me(client, jwt.encode(claims, "not-this-servers-key-not-this-servers-key", algorithm=ALGORITHM)) == 401
    other = "HS512" if ALGORITHM != "HS512" else "HS256"
    assert _me(client, jwt.encode(claims, SECRET_KEY, algorithm=other)) == 401


def test_an_expired_token_or_one_without_expiry_is_refused(client, claims):
    expired = {**claims, "exp": int((datetime.now(timezone.utc) - timedelta(minutes=1)).timestamp())}
    assert _me(client, jwt.encode(expired, SECRET_KEY, algorithm=ALGORITHM)) == 401
    no_expiry = {key: value for key, value in claims.items() if key != "exp"}
    assert _me(client, jwt.encode(no_expiry, SECRET_KEY, algorithm=ALGORITHM)) == 401


@pytest.mark.parametrize("value,accepted", [("none", False), ("RS256", False), ("hs384", True), ("HS256", True)])
def test_the_algorithm_setting_accepts_only_hmac(value, accepted):
    env = {**os.environ, "ENVIRONMENT": "test", "ALGORITHM": value}
    run = subprocess.run([sys.executable, "-c", "import app.auth.security as s; print(s.ALGORITHM)"],
                         cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
    if accepted:
        assert run.returncode == 0 and run.stdout.strip() == value.upper(), run.stderr
    else:
        assert run.returncode != 0 and "ALGORITHM must be one of HS256, HS384, HS512" in run.stderr
