"""Regression: anyone could create an organization and become its admin.

POST /auth/register-organization was unauthenticated and returned the new admin's tokens. Owner decision
(2026-11-01): only administrators of the main organization (the one holding the programme's records) create
organizations. The caller gets no session for the new organization's admin.
"""
import pytest

from app.models import AuditEvent

from .two_organizations import add_organization, add_user, headers, login

NEW_ORG = {"organization": {"name": "Partner Lab", "slug": "partner-lab"},
           "admin_username": "partner_admin", "admin_password": "Partner!Pass-2026"}


def test_anonymous_callers_cannot_create_an_organization(client):
    assert client.post("/auth/register-organization", json=NEW_ORG).status_code == 401


@pytest.mark.parametrize("role", ["viewer", "embryologist", "veterinarian", "researcher"])
def test_non_admins_of_the_main_organization_cannot(client, db_session, admin_org_id, role):
    add_user(db_session, admin_org_id, f"creator_{role}", role)
    response = client.post("/auth/register-organization", json=NEW_ORG, headers=headers(login(client, f"creator_{role}")))
    assert response.status_code == 403


def test_admins_of_another_organization_cannot(client, db_session):
    other = add_organization(db_session, "creation-other-org")
    add_user(db_session, other.organization_id, "creation_other_admin", "admin")
    response = client.post("/auth/register-organization", json=NEW_ORG,
                           headers=headers(login(client, "creation_other_admin")))
    assert response.status_code == 403
    assert "main organization" in response.json()["detail"]


@pytest.mark.parametrize("role", ["admin", "organization_admin"])
def test_main_organization_admins_can_and_get_no_tokens(client, db_session, admin_org_id, role):
    add_user(db_session, admin_org_id, f"main_{role}", role)
    response = client.post("/auth/register-organization", json=NEW_ORG, headers=headers(login(client, f"main_{role}")))
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["organization"]["slug"] == "partner-lab" and body["role"] == "admin"
    assert "access_token" not in body and "refresh_token" not in body
    # The new admin signs in with the password that was set, and lands in the new organization.
    me = client.get("/auth/me", headers=headers(login(client, "partner_admin", "Partner!Pass-2026")))
    assert me.json()["organization_id"] == body["organization"]["organization_id"]
    assert db_session.query(AuditEvent).filter_by(event_type="admin.organization.created").count() == 1
