"""Regression: organizations could be created through the API.

POST /auth/register-organization was once open to anyone and returned the new admin's tokens; then only the main
organization's admins could use it. Owner decision (2026-11-01): OVULITE runs as one organization and no other may
exist, so the endpoint is retired for everyone.
"""
import pytest

from app.models import Organization

from .two_organizations import add_user, headers, login

NEW_ORG = {"organization": {"name": "Partner Lab", "slug": "partner-lab"},
           "admin_username": "partner_admin", "admin_password": "Partner!Pass-2026"}


def test_anonymous_callers_cannot_create_an_organization(client, db_session):
    before = db_session.query(Organization).count()
    assert client.post("/auth/register-organization", json=NEW_ORG).status_code == 410
    assert db_session.query(Organization).count() == before


@pytest.mark.parametrize("role", ["admin", "organization_admin", "viewer"])
def test_no_one_can_create_an_organization(client, db_session, admin_org_id, role):
    add_user(db_session, admin_org_id, f"creator_{role}", role)
    before = db_session.query(Organization).count()
    response = client.post("/auth/register-organization", json=NEW_ORG, headers=headers(login(client, f"creator_{role}")))
    assert response.status_code == 410
    assert "single organization" in response.json()["detail"]
    assert db_session.query(Organization).count() == before
