"""Regression: a self sign-up became an active viewer in the organization that holds the real records.

Anyone could register and, at once, read every transfer through the API, including full CSV exports. Owner decision
(2026-11-01): sign-ups wait for an administrator's approval and can do nothing until then. The same holds for a first
Google sign-in and for the demo Google login.
"""
import pytest

from app.models import AuditEvent
from app.models.user import User

from .two_organizations import add_organization, add_user, headers, login

PASSWORD = "Signup!Pass-2026"


def sign_up(client, username="applicant@example.com"):
    response = client.post("/auth/register", json={"username": username, "password": PASSWORD, "email": username,
                                                   "signup_reason": "Buying embryos"})
    assert response.status_code == 201, response.text
    return response.json()


def try_login(client, username="applicant@example.com"):
    return client.post("/auth/login", data={"username": username, "password": PASSWORD})


def test_a_sign_up_waits_for_approval(client, db_session):
    account = sign_up(client)
    assert account["active"] is False
    refused = try_login(client)
    assert refused.status_code == 403
    assert "waiting for an administrator's approval" in refused.json()["detail"]
    # A wrong password still says only "invalid", so the approval message reveals nothing to a stranger.
    wrong = client.post("/auth/login", data={"username": "applicant@example.com", "password": "nope-nope"})
    assert (wrong.status_code, wrong.json()["detail"]) == (401, "Invalid username or password")


def test_an_admin_sees_the_request_and_approves_it_as_a_viewer(client, auth_headers, db_session):
    """FR1.18: approving a sign-up grants the viewer role only. A staff role is a separate change, audited (FR1.19)."""
    user_id = sign_up(client)["user_id"]
    listed = client.get("/admin/users", headers=auth_headers).json()["items"]
    assert [u["approval_status"] for u in listed if u["user_id"] == user_id] == ["pending"]

    refused = client.post(f"/admin/users/{user_id}/approve", headers=auth_headers, json={"role": "researcher"})
    assert refused.status_code == 422, refused.text
    approved = client.post(f"/admin/users/{user_id}/approve", headers=auth_headers)
    assert approved.status_code == 200, approved.text
    assert (approved.json()["active"], approved.json()["role"], approved.json()["approval_status"]) == \
        (True, "viewer", "approved")
    assert try_login(client).status_code == 200
    assert db_session.query(AuditEvent).filter_by(event_type="admin.user.approved", target_id=str(user_id)).count() == 1

    changes_before = db_session.query(AuditEvent).filter_by(target_id=str(user_id)).count()
    promoted = client.put(f"/admin/users/{user_id}", headers=auth_headers, json={"role": "researcher"})
    assert (promoted.status_code, promoted.json()["role"]) == (200, "researcher"), promoted.text
    assert db_session.query(AuditEvent).filter_by(target_id=str(user_id)).count() > changes_before


def test_approval_without_a_role_keeps_the_viewer_role(client, auth_headers):
    user_id = sign_up(client)["user_id"]
    approved = client.post(f"/admin/users/{user_id}/approve", headers=auth_headers)
    assert (approved.status_code, approved.json()["role"]) == (200, "viewer")


def test_a_rejected_sign_up_cannot_log_in_and_can_be_approved_later(client, auth_headers, db_session):
    user_id = sign_up(client)["user_id"]
    assert client.post(f"/admin/users/{user_id}/reject", headers=auth_headers).status_code == 204
    refused = try_login(client)
    assert refused.status_code == 403 and "not approved" in refused.json()["detail"]
    assert db_session.query(AuditEvent).filter_by(event_type="admin.user.rejected", target_id=str(user_id)).count() == 1
    assert client.post(f"/admin/users/{user_id}/approve", headers=auth_headers).status_code == 200
    assert try_login(client).status_code == 200


def test_activating_a_pending_account_must_go_through_approval(client, auth_headers):
    user_id = sign_up(client)["user_id"]
    response = client.put(f"/admin/users/{user_id}", headers=auth_headers, json={"active": True})
    assert response.status_code == 409


def test_only_admins_of_the_same_organization_approve(client, db_session, admin_org_id):
    user_id = sign_up(client)["user_id"]
    add_user(db_session, admin_org_id, "approval_embryologist", "embryologist")
    other = add_organization(db_session, "approval-other-org")
    add_user(db_session, other.organization_id, "approval_other_admin", "admin")
    assert client.post(f"/admin/users/{user_id}/approve",
                       headers=headers(login(client, "approval_embryologist"))).status_code == 403
    assert client.post(f"/admin/users/{user_id}/approve",
                       headers=headers(login(client, "approval_other_admin"))).status_code == 404


def test_an_account_an_admin_created_needs_no_approval(client, auth_headers):
    created = client.post("/admin/users", headers=auth_headers,
                          json={"username": "made_by_admin", "password": "Created!Pass-2026", "role": "viewer"})
    assert created.status_code == 201
    assert created.json()["approval_status"] == "approved"
    assert client.post(f"/admin/users/{created.json()['user_id']}/approve", headers=auth_headers).status_code == 409


def test_the_demo_google_login_waits_for_approval_too(client, auth_headers, db_session, monkeypatch):
    monkeypatch.setenv("OVULITE_ENABLE_DEMO_GOOGLE", "true")
    first = client.post("/auth/google/mock")
    assert first.status_code == 403 and "approval" in first.json()["detail"]
    demo = db_session.query(User).filter_by(username="google_demo").one()
    assert client.post(f"/admin/users/{demo.user_id}/approve", headers=auth_headers).status_code == 200
    assert client.post("/auth/google/mock").status_code == 200
    client.post(f"/admin/users/{demo.user_id}/password", headers=auth_headers, json={"new_password": "Unused!Pass-2026"})
    assert client.delete(f"/admin/users/{demo.user_id}", headers=auth_headers).status_code == 204
    assert client.post("/auth/google/mock").status_code == 403, "a deactivated demo account no longer signs in"
