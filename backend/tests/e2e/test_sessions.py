"""Live checks of PLAN step 2.5: sign-in limits, the refresh cookie, the idle period, invitations (SRS FR1.7, FR1.19,
FR1.22, SEC-16). Each check that uses the cookie opens its own client, so the session-wide client keeps none.

The throttling check stands in for other client addresses through X-Forwarded-For, which the QA app believes from this
machine (scripts/start-qa-app.ps1 sets OVULITE_TRUSTED_PROXIES=127.0.0.1). A backend started without that setting
counts the attempts against this machine, and sign-in from it pauses for up to a minute.
"""
import uuid

import httpx
import jwt
import pytest

from .helpers import BASE, PASSWORD, STAFF, bearer, login, unique

# CI runs the live checks with -m e2e: a file without this mark is left out there.
pytestmark = pytest.mark.e2e

APP = {"X-Ovulite-Request": "1"}


@pytest.fixture
def fresh(client):
    """A client of its own, so its cookie is its own. Asks for `client` first, which skips without a live backend."""
    with httpx.Client(base_url=BASE, timeout=30) as own:
        yield own


def test_fr1_22_one_username_is_throttled_from_any_address(client):
    nobody = unique("qa_nobody")
    statuses = [client.post("/auth/login", data={"username": nobody, "password": "wrong-password"},
                            headers={"X-Forwarded-For": f"203.0.113.{n + 20}"}).status_code for n in range(11)]
    assert statuses == [401] * 10 + [429]


def test_sec16_the_refresh_token_is_only_in_an_httponly_cookie(fresh):
    response = login(fresh, STAFF["researcher"])
    assert response.status_code == 200
    assert response.json()["refresh_token"] is None
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith("ovulite_refresh=") and "httponly" in cookie and "samesite=strict" in cookie
    assert "path=/auth" in cookie


def test_sec16_renewal_through_the_cookie_needs_the_app_header(fresh):
    assert login(fresh, STAFF["researcher"]).status_code == 200
    assert fresh.post("/auth/refresh").status_code == 403
    renewed = fresh.post("/auth/refresh", headers=APP)
    assert renewed.status_code == 200 and renewed.json()["refresh_token"] is None


def test_fr1_7_the_session_lives_for_the_idle_period(fresh):
    answer = login(fresh, STAFF["researcher"]).json()
    claims = jwt.decode(fresh.cookies["ovulite_refresh"], options={"verify_signature": False})
    lifetime = claims["exp"] - claims["auth_time"]
    # The refresh token lives for the idle period plus the browser's 5-minute renewal interval, never 7 days.
    assert abs(lifetime - (answer["idle_timeout_minutes"] + 5) * 60) <= 5


def test_fr1_7_logout_ends_the_session_on_the_server(fresh):
    signed_in = login(fresh, STAFF["researcher"])
    assert fresh.post("/auth/logout", headers={**bearer(signed_in), **APP}).status_code == 204
    fresh.cookies.clear()
    assert fresh.post("/auth/refresh", headers=APP).status_code == 401


def test_fr1_19_an_invited_researcher_joins(client, admin, fresh):
    organization = client.get("/organizations/me", headers=admin).json()["organization_id"]
    email = f"{unique('qa_invited')}@ovulite-qa.org"
    created = client.post(f"/organizations/{organization}/invitations", headers=admin,
                          json={"email": email, "role": "researcher"})
    assert created.status_code == 201, created.text
    token = created.json()["invite_token"]
    listed = client.get(f"/organizations/{organization}/invitations", headers=admin).json()
    assert all("token" not in row and "invite_token" not in row for row in listed)

    preview = fresh.get(f"/auth/invitations/{token}")
    assert (preview.status_code, preview.json()["role"], preview.json()["email"]) == (200, "researcher", email)
    username = f"qa_inv_{uuid.uuid4().hex[:8]}"
    accepted = fresh.post(f"/auth/invitations/{token}/accept", json={"username": username, "password": PASSWORD})
    assert accepted.status_code == 201, accepted.text
    assert login(fresh, username).status_code == 200
    assert fresh.get(f"/auth/invitations/{token}").status_code == 409


def test_fr1_19_a_cancelled_invitation_stops_working(client, admin, fresh):
    organization = client.get("/organizations/me", headers=admin).json()["organization_id"]
    created = client.post(f"/organizations/{organization}/invitations", headers=admin,
                          json={"email": f"{unique('qa_cancel')}@ovulite-qa.org", "role": "embryologist"}).json()
    cancelled = client.post(f"/organizations/{organization}/invitations/{created['invitation_id']}/cancel", headers=admin)
    assert cancelled.status_code == 200
    assert fresh.get(f"/auth/invitations/{created['invite_token']}").status_code == 410
