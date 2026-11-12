"""Regression: logout and password reset did not end a session.

Logout revoked only the access token, and /auth/refresh never checked revocation or rotated, so the 7-day refresh
token kept minting access tokens after logout. An admin password reset changed the hash and nothing else, so the
user's existing tokens kept working. Tokens now carry their login session (`sid`) and a fingerprint of the password
they were issued under (`pwv`); refresh tokens are spent on use.
"""
from datetime import datetime, timedelta, timezone

import pytest
import jwt

from app.auth.security import create_access_token, create_refresh_token
from app.models import RevokedToken

from .two_organizations import PASSWORD, add_user, login


def _claims(token: str) -> dict:
    """A token's claims, read without checking its signature (what python-jose called get_unverified_claims)."""
    return jwt.decode(token, options={"verify_signature": False})


def me(client, tokens):
    return client.get("/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}).status_code


def refresh(client, tokens):
    return client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})


@pytest.fixture
def staff(db_session, admin_org_id):
    return add_user(db_session, admin_org_id, "session_staff", "embryologist")


def test_logout_ends_the_refresh_token_too(client, staff):
    tokens = login(client, "session_staff")
    out = client.post("/auth/logout", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert out.status_code == 204
    assert me(client, tokens) == 401
    assert refresh(client, tokens).status_code == 401


def test_logout_leaves_the_users_other_sessions_open(client, staff):
    laptop, phone = login(client, "session_staff"), login(client, "session_staff")
    client.post("/auth/logout", headers={"Authorization": f"Bearer {laptop['access_token']}"})
    assert me(client, laptop) == 401
    assert me(client, phone) == 200
    assert refresh(client, phone).status_code == 200


def test_refresh_rotates_and_a_spent_token_is_refused(client, staff):
    first = login(client, "session_staff")
    second = refresh(client, first)
    assert second.status_code == 200
    second = second.json()
    assert second["refresh_token"] != first["refresh_token"]

    # The same token again, seconds later (two tabs refreshing together): refused, but the session lives on.
    assert refresh(client, first).status_code == 401
    assert me(client, second) == 200
    assert refresh(client, second).status_code == 200


def test_a_replayed_refresh_token_ends_the_session(client, db_session, staff):
    first = login(client, "session_staff")
    second = refresh(client, first).json()
    spent = db_session.get(RevokedToken, _claims(first["refresh_token"])["jti"])
    spent.revoked_at = datetime.now(timezone.utc) - timedelta(minutes=5)  # replayed long after it was spent
    db_session.flush()

    assert refresh(client, first).status_code == 401
    assert refresh(client, second).status_code == 401, "the whole session is ended, not just the replayed token"
    assert me(client, second) == 401


def test_an_admin_password_reset_ends_the_users_sessions(client, auth_headers, staff):
    tokens = login(client, "session_staff")
    reset = client.post(f"/admin/users/{staff.user_id}/password", headers=auth_headers,
                        json={"new_password": "Brand-New!Pass-2026"})
    assert reset.status_code == 204, reset.text
    assert me(client, tokens) == 401
    assert refresh(client, tokens).status_code == 401
    assert me(client, login(client, "session_staff", "Brand-New!Pass-2026")) == 200
    assert client.post("/auth/login", data={"username": "session_staff", "password": PASSWORD}).status_code == 401


def test_an_expired_refresh_token_is_refused(client, staff):
    claims = _claims(login(client, "session_staff")["refresh_token"])
    expired = create_refresh_token({k: claims[k] for k in ("sub", "org_id", "sid", "pwv")},
                                   expires_delta=timedelta(seconds=-1))
    assert client.post("/auth/refresh", json={"refresh_token": expired}).status_code == 401


def test_a_token_without_a_session_is_refused(client, staff):
    """Tokens issued before sessions existed (no sid, no pwv) are not honoured."""
    legacy = create_access_token({"sub": "session_staff", "role": "embryologist", "org_id": staff.organization_id})
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {legacy}"}).status_code == 401
