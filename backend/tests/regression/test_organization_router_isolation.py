"""Regression: any `admin` could manage another organization's members and invitations.

The organizations router let role "admin" act on any organization_id. Anyone can become the admin of a new
organization through /auth/register-organization, so a stranger could list organization 1's members, read its
invitation tokens and create admin invitations in it. Members and invitations are now the caller's own
organization's only, and an invitation's token is shown once, when it is created.
"""
import pytest

from .two_organizations import add_organization, add_user, headers, login

INVITE = {"email": "invitee@example.com", "role": "admin", "expires_at": "2027-01-01T00:00:00Z"}


@pytest.fixture
def two_admins(client, auth_headers, admin_org_id, db_session):
    other = add_organization(db_session, "router-other-org")
    add_user(db_session, other.organization_id, "router_other_admin", "admin")
    add_user(db_session, other.organization_id, "router_other_orgadmin", "organization_admin")
    return {
        "mine": admin_org_id,
        "theirs": other.organization_id,
        "my_headers": auth_headers,
        "their_admin": headers(login(client, "router_other_admin")),
        "their_orgadmin": headers(login(client, "router_other_orgadmin")),
    }


@pytest.mark.parametrize("who", ["their_admin", "their_orgadmin"])
@pytest.mark.parametrize("method,suffix", [("GET", "members"), ("GET", "invitations"), ("POST", "invitations")])
def test_another_organization_is_refused(client, two_admins, who, method, suffix):
    response = client.request(method, f"/organizations/{two_admins['mine']}/{suffix}", headers=two_admins[who],
                              json=INVITE if method == "POST" else None)
    assert response.status_code == 403, response.text


def test_a_new_organizations_admin_gets_no_reach_into_others(client, two_admins):
    """Organizations are now created by the main organization's admins (test_organization_creation.py)."""
    registered = client.post("/auth/register-organization", headers=two_admins["my_headers"], json={
        "organization": {"name": "Stranger Org", "slug": "stranger-org"},
        "admin_username": "stranger_admin", "admin_password": "Stranger!Pass-2026"})
    assert registered.status_code == 201, registered.text
    stranger = headers(login(client, "stranger_admin", "Stranger!Pass-2026"))
    for method, suffix in (("GET", "members"), ("GET", "invitations"), ("POST", "invitations")):
        response = client.request(method, f"/organizations/{two_admins['mine']}/{suffix}", headers=stranger,
                                  json=INVITE if method == "POST" else None)
        assert response.status_code == 403, (suffix, response.text)


def test_own_organization_still_works_and_lists_no_tokens(client, two_admins):
    mine, my_headers = two_admins["mine"], two_admins["my_headers"]
    created = client.post(f"/organizations/{mine}/invitations", headers=my_headers, json=INVITE)
    assert created.status_code == 201, created.text
    assert created.json()["token"], "the creator sees the token once"

    listed = client.get(f"/organizations/{mine}/invitations", headers=my_headers)
    assert listed.status_code == 200
    assert [i["email"] for i in listed.json()] == ["invitee@example.com"]
    assert all("token" not in i for i in listed.json())

    members = client.get(f"/organizations/{mine}/members", headers=my_headers)
    assert members.status_code == 200
