"""Regression: sign-up and first-admin bootstrap could hand out admin access.

/auth/register is unauthenticated and took role and organization_id from the caller, so anyone could create an
admin in any organization. The first admin was always admin/ovulite2026, a password published in the repository,
including on a fresh production database, and /auth/seed would create it for any caller.
"""
import pytest

from app.api import auth as auth_api
from app.auth.security import verify_password
from app.models import Organization
from app.models.user import User


def register(client, **fields):
    body = {"username": "new_signup", "password": "Signup!2026",
            "signup_reason": "We breed dairy heifers and want to know your results", **fields}
    return client.post("/auth/register", json=body)


def test_sign_up_cannot_choose_a_role(client, db_session):
    response = register(client, role="admin")
    assert response.status_code == 403, response.text
    assert db_session.query(User).filter_by(username="new_signup").count() == 0


def test_sign_up_cannot_choose_an_organization(client, db_session):
    other = Organization(name="Signup target org", slug="signup-target-org")
    db_session.add(other)
    db_session.flush()
    response = register(client, organization_id=other.organization_id)
    assert response.status_code == 403, response.text
    assert db_session.query(User).filter_by(username="new_signup").count() == 0


def test_sign_up_needs_eight_characters(client):
    assert register(client, password="short").status_code == 422


def test_sign_up_still_makes_a_viewer_in_the_default_organization(client, db_session):
    response = register(client, full_name="New Person", email="new@example.com")
    assert response.status_code == 201, response.text
    user = db_session.query(User).filter_by(username="new_signup").one()
    assert user.role == "viewer"
    assert db_session.get(Organization, user.organization_id).slug == "ovulite-default"
    # It waits for an administrator's approval before it can log in (tests/regression/test_sign_up_approval.py).
    login = client.post("/auth/login", data={"username": "new_signup", "password": "Signup!2026"})
    assert login.status_code == 403, login.text


@pytest.mark.parametrize("configured", [None, "short-pw", "ovulite2026"])
def test_production_creates_no_admin_without_a_safe_password(db_session, monkeypatch, configured):
    monkeypatch.setattr(auth_api, "ENVIRONMENT", "production")
    if configured is None:
        monkeypatch.delenv("OVULITE_INITIAL_ADMIN_PASSWORD", raising=False)
    else:
        monkeypatch.setenv("OVULITE_INITIAL_ADMIN_PASSWORD", configured)
    assert auth_api.ensure_default_admin(db_session) is False
    assert db_session.query(User).count() == 0


def test_production_admin_uses_the_configured_password(db_session, monkeypatch):
    monkeypatch.setattr(auth_api, "ENVIRONMENT", "production")
    monkeypatch.setenv("OVULITE_INITIAL_ADMIN_PASSWORD", "a-long-configured-pass")
    assert auth_api.ensure_default_admin(db_session) is True
    admin = db_session.query(User).filter_by(username="admin").one()
    assert verify_password("a-long-configured-pass", admin.password_hash)
    assert not verify_password("ovulite2026", admin.password_hash)


@pytest.mark.parametrize("environment,enabled,allowed", [
    ("development", None, False),
    ("development", "false", False),
    ("development", "true", True),
    ("production", "true", False),
])
def test_demo_google_login_is_off_unless_enabled_and_never_in_production(client, monkeypatch, environment, enabled,
                                                                         allowed):
    monkeypatch.setattr(auth_api, "ENVIRONMENT", environment)
    if enabled is None:
        monkeypatch.delenv("OVULITE_ENABLE_DEMO_GOOGLE", raising=False)
    else:
        monkeypatch.setenv("OVULITE_ENABLE_DEMO_GOOGLE", enabled)
    response = client.post("/auth/google/mock")
    assert response.status_code == 403
    # Past the switch, a first demo sign-in creates the pending account and is told it waits for approval.
    assert ("approval" in response.json()["detail"]) is allowed


def test_development_keeps_the_documented_login(db_session, monkeypatch):
    monkeypatch.setattr(auth_api, "ENVIRONMENT", "development")
    monkeypatch.delenv("OVULITE_INITIAL_ADMIN_PASSWORD", raising=False)
    assert auth_api.ensure_default_admin(db_session) is True
    admin = db_session.query(User).filter_by(username="admin").one()
    assert verify_password("ovulite2026", admin.password_hash)


def test_seed_route_is_refused_in_production(client, db_session, monkeypatch):
    monkeypatch.setattr(auth_api, "ENVIRONMENT", "production")
    assert client.post("/auth/seed").status_code == 403
    assert db_session.query(User).count() == 0
