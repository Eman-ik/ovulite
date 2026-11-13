"""Regression: any `admin` could manage another organization's members and invitations.

The organizations router let role "admin" act on any organization_id. Anyone could become the admin of a new
organization through /auth/register-organization, so a stranger could list organization 1's members, read its
invitation tokens and create admin invitations in it. Members and invitations are now the caller's own
organization's only, and an invitation's token is shown once, when it is created. (Creating organizations is now
retired altogether; the second organization here is built directly, as a safety-net check.)
"""
import pytest

from .two_organizations import add_organization, add_user, headers, login

# The server sets the expiry (7 days, PLAN 2.5); an expiry sent with the invitation is refused as unknown (SEC-14).
INVITE = {"email": "invitee@example.com", "role": "admin"}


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


def test_own_organization_still_works_and_lists_no_tokens(client, two_admins):
    mine, my_headers = two_admins["mine"], two_admins["my_headers"]
    created = client.post(f"/organizations/{mine}/invitations", headers=my_headers, json=INVITE)
    assert created.status_code == 201, created.text
    assert created.json()["invite_token"], "the creator sees the token once"

    listed = client.get(f"/organizations/{mine}/invitations", headers=my_headers)
    assert listed.status_code == 200
    assert [i["email"] for i in listed.json()] == ["invitee@example.com"]
    assert all("token" not in i and "invite_token" not in i for i in listed.json())

    members = client.get(f"/organizations/{mine}/members", headers=my_headers)
    assert members.status_code == 200
