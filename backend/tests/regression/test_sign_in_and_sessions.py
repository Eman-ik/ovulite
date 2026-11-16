"""Regression: PLAN step 2.5, sign-in and sessions (SRS FR1.7, FR1.19, FR1.22, SEC-12, SEC-16; security review P4, P5, P7).

Before this step sign-in had no limit and believed any X-Forwarded-For header; a session never ended for inactivity and
the browser renewed it every 25 minutes regardless; the 7-day refresh token sat in localStorage; nothing accepted an
invitation, whose token was stored in plain text; five scripts carried the published database password.
"""
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest

from app.api.auth import REFRESH_COOKIE, invitation_token_digest
from app.auth.security import create_refresh_token, password_fingerprint
from app.models.audit_event import AUTH_ACCOUNT_LOCKED, AuditEvent
from app.models.organization import OrganizationInvitation
from app.models.user import User

from .two_organizations import PASSWORD, add_user, headers, login

APP = {"X-Ovulite-Request": "1"}  # what the web app sends with every cookie request


def _claims(token):
    return jwt.decode(token, options={"verify_signature": False})


def _bad_login(client, username, extra=None):
    return client.post("/auth/login", data={"username": username, "password": "wrong-password-1"}, headers=extra or {})


@pytest.fixture
def staff(db_session, admin_org_id):
    return add_user(db_session, admin_org_id, "session_staff", "embryologist")


@pytest.fixture
def admin(client, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "invite_admin", "admin")
    return headers(login(client, "invite_admin"))


# ── FR1.22, SEC-12: throttling ────────────────────────────────────────────────────────────────────────────────────────

def test_ten_failed_sign_ins_a_minute_then_the_address_waits(client, db_session, admin_org_id):
    for n in range(10):
        add_user(db_session, admin_org_id, f"spray_{n}", "researcher")
    for n in range(10):  # one wrong password for each of ten accounts: no account reaches its own lockout
        assert _bad_login(client, f"spray_{n}").status_code == 401
    refused = client.post("/auth/login", data={"username": "spray_0", "password": PASSWORD})
    assert refused.status_code == 429, "the right password is not even checked once the address is throttled"
    assert 1 <= int(refused.headers["Retry-After"]) <= 60
    assert "Try again in" in refused.json()["detail"]


def test_an_address_that_comes_back_waits_longer_each_time(client, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("app.auth.throttle.time.monotonic", lambda: clock[0])
    waits = []
    for _ in range(3):
        for n in range(10):
            _bad_login(client, f"user-{n}")
        refused = _bad_login(client, "user-0")
        assert refused.status_code == 429
        waits.append(int(refused.headers["Retry-After"]))
        clock[0] += waits[-1] + 1
    assert waits == [60, 120, 240], "the wait doubles each time within 15 minutes"
    clock[0] += 16 * 60
    for n in range(10):
        _bad_login(client, f"user-{n}")
    assert int(_bad_login(client, "user-0").headers["Retry-After"]) == 60, "after 15 quiet minutes it starts again"


def test_a_username_never_waits_more_than_a_minute(client, monkeypatch):
    """FR1.22: failures sent from elsewhere cannot keep a real user out indefinitely."""
    monkeypatch.setenv("OVULITE_TRUSTED_PROXIES", "testclient")
    clock = [1000.0]
    monkeypatch.setattr("app.auth.throttle.time.monotonic", lambda: clock[0])
    for round_ in range(3):
        for n in range(10):
            _bad_login(client, "target", {"X-Forwarded-For": f"203.0.113.{round_ * 10 + n}"})
        refused = _bad_login(client, "target", {"X-Forwarded-For": "198.51.100.200"})
        assert refused.status_code == 429 and int(refused.headers["Retry-After"]) <= 60
        clock[0] += 61


def test_successful_sign_ins_cost_nothing(client, staff):
    for _ in range(15):
        assert client.post("/auth/login", data={"username": "session_staff", "password": PASSWORD}).status_code == 200


def test_one_username_from_many_addresses_is_throttled_too(client, monkeypatch, staff):
    monkeypatch.setenv("OVULITE_TRUSTED_PROXIES", "testclient")  # the test client stands for the proxy
    statuses = [_bad_login(client, "nobody-here", {"X-Forwarded-For": f"203.0.113.{n}"}).status_code
                for n in range(11)]
    assert statuses == [401] * 10 + [429]


def test_a_forged_forwarded_address_is_not_believed(client, staff):
    # No trusted proxy is configured: every request counts against the real peer, whatever the header claims.
    statuses = [_bad_login(client, f"user-{n}", {"X-Forwarded-For": f"198.51.100.{n}"}).status_code for n in range(11)]
    assert statuses[-1] == 429


def test_the_audit_log_records_the_real_address(client, db_session, staff, monkeypatch):
    def signed_in_from(forwarded):
        client.post("/auth/login", data={"username": "session_staff", "password": PASSWORD},
                    headers={"X-Forwarded-For": forwarded})
        row = (db_session.query(AuditEvent).filter(AuditEvent.event_type == "auth.login.success")
               .order_by(AuditEvent.audit_id.desc()).first())
        return row.ip_address

    assert signed_in_from("198.51.100.7") == "testclient", "a client cannot choose the address it is recorded under"
    monkeypatch.setenv("OVULITE_TRUSTED_PROXIES", "testclient")
    assert signed_in_from("198.51.100.8") == "198.51.100.8", "behind the trusted proxy, the forwarded address is kept"


def test_sign_up_is_limited_per_address(client):
    statuses = [client.post("/auth/register", json={"username": f"prospect{n}", "password": "Prospect!Pass-2026",
                                                     "email": f"p{n}@example.com",
                                                     "signup_reason": "Buying embryos"}).status_code
                for n in range(11)]
    assert statuses == [201] * 10 + [429]


# ── SEC-16: the refresh token stays out of page scripts ──────────────────────────────────────────────────────────────

def test_sign_in_puts_the_refresh_token_in_an_httponly_cookie_only(client, staff):
    response = client.post("/auth/login", data={"username": "session_staff", "password": PASSWORD})
    assert response.status_code == 200
    assert response.json()["refresh_token"] is None
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{REFRESH_COOKIE}=")
    for flag in ("HttpOnly", "SameSite=strict", "Path=/auth"):
        assert flag.lower() in cookie.lower()
    assert "secure" not in cookie.lower(), "outside production the cookie must work over http://localhost"
    assert response.json()["idle_timeout_minutes"] == 30


def test_the_cookie_is_secure_in_production(client, staff, monkeypatch):
    monkeypatch.setattr("app.api.auth.ENVIRONMENT", "production")
    response = client.post("/auth/login", data={"username": "session_staff", "password": PASSWORD})
    assert "secure" in response.headers["set-cookie"].lower()


def test_renewal_by_cookie_needs_the_app_header_and_never_returns_the_token(client, staff):
    client.post("/auth/login", data={"username": "session_staff", "password": PASSWORD})
    assert client.post("/auth/refresh").status_code == 403, "another site cannot make the browser renew a session"
    renewed = client.post("/auth/refresh", headers=APP)
    assert renewed.status_code == 200
    assert renewed.json()["refresh_token"] is None
    assert renewed.headers["set-cookie"].startswith(f"{REFRESH_COOKIE}=")
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {renewed.json()['access_token']}"}).status_code == 200


def test_scripts_still_get_the_refresh_token_when_they_ask(client, staff):
    tokens = login(client, "session_staff")  # sends X-Ovulite-Refresh-Token: body
    assert tokens["refresh_token"]
    renewed = client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert renewed.status_code == 200 and renewed.json()["refresh_token"]


def test_logout_by_cookie_after_the_access_token_expired(client, staff):
    client.post("/auth/login", data={"username": "session_staff", "password": PASSWORD})
    out = client.post("/auth/logout", headers={"Authorization": "Bearer expired.or.bad", **APP})
    assert out.status_code == 204
    assert f"{REFRESH_COOKIE}=" in out.headers["set-cookie"] and "max-age=0" in out.headers["set-cookie"].lower()
    client.cookies.clear()
    # The session is over on the server too, not only in the browser.
    assert client.post("/auth/refresh", headers=APP).status_code == 401


# ── FR1.7: inactivity ─────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_refresh_token_lives_for_the_idle_period_only(client, staff, monkeypatch):
    monkeypatch.setenv("OVULITE_IDLE_TIMEOUT_MINUTES", "2")
    tokens = login(client, "session_staff")
    refresh = _claims(tokens["refresh_token"])
    access = _claims(tokens["access_token"])
    assert refresh["exp"] - refresh["iat" if "iat" in refresh else "auth_time"] <= 7 * 60 + 5  # 2 minutes + 5 renewal
    assert access["exp"] <= refresh["exp"] + 5
    assert tokens["idle_timeout_minutes"] == 2


def _session_token(user, *, auth_time, expires=timedelta(minutes=10)):
    return create_refresh_token(
        data={"sub": user.username, "org_id": user.organization_id, "sid": "idle-test-session",
              "pwv": password_fingerprint(user.password_hash), "auth_time": auth_time},
        expires_delta=expires,
    )


def test_an_idle_session_cannot_be_renewed(client, staff):
    expired = _session_token(staff, auth_time=int(datetime.now(timezone.utc).timestamp()), expires=timedelta(seconds=-1))
    assert client.post("/auth/refresh", json={"refresh_token": expired}).status_code == 401


def test_no_session_outlives_seven_days_however_active(client, staff):
    old = int((datetime.now(timezone.utc) - timedelta(days=8)).timestamp())
    assert client.post("/auth/refresh", json={"refresh_token": _session_token(staff, auth_time=old)}).status_code == 401
    fresh = int(datetime.now(timezone.utc).timestamp())
    assert client.post("/auth/refresh", json={"refresh_token": _session_token(staff, auth_time=fresh)}).status_code == 200


def test_tokens_from_before_this_step_are_refused(client, staff):
    legacy = create_refresh_token(data={"sub": staff.username, "org_id": staff.organization_id, "sid": "legacy",
                                        "pwv": password_fingerprint(staff.password_hash)})
    assert client.post("/auth/refresh", json={"refresh_token": legacy}).status_code == 401


# ── FR1.19: invitations ───────────────────────────────────────────────────────────────────────────────────────────────

def _invite(client, admin, org, email="new.vet@example.com", role="veterinarian"):
    return client.post(f"/organizations/{org}/invitations", headers=admin, json={"email": email, "role": role})


def test_an_invited_vet_joins_with_the_role_and_email_of_the_invitation(client, db_session, admin, admin_org_id):
    created = _invite(client, admin, admin_org_id)
    assert created.status_code == 201, created.text
    token = created.json()["invite_token"]
    assert created.json()["invite_path"] == f"/invite/{token}"
    expires = datetime.fromisoformat(created.json()["expires_at"].replace("Z", "+00:00"))
    expires = expires if expires.tzinfo else expires.replace(tzinfo=timezone.utc)
    assert timedelta(days=6, hours=23) < expires - datetime.now(timezone.utc) <= timedelta(days=7)

    stored = db_session.query(OrganizationInvitation).one()
    assert stored.token == invitation_token_digest(token) and token not in stored.token, "only the digest is kept"

    preview = client.get(f"/auth/invitations/{token}")
    assert preview.status_code == 200
    assert preview.json()["email"] == "new.vet@example.com" and preview.json()["role"] == "veterinarian"

    accepted = client.post(f"/auth/invitations/{token}/accept",
                           json={"username": "new_vet", "full_name": "New Vet", "password": "Invited!Vet-2026"})
    assert accepted.status_code == 201, accepted.text
    user = db_session.query(User).filter(User.username == "new_vet").one()
    assert (user.role, user.email, user.active) == ("veterinarian", "new.vet@example.com", True)
    assert client.post("/auth/login", data={"username": "new_vet", "password": "Invited!Vet-2026"}).status_code == 200

    again = client.post(f"/auth/invitations/{token}/accept",
                        json={"username": "second_vet", "password": "Invited!Vet-2026"})
    assert again.status_code == 409


def test_invitation_links_that_do_not_work(client, db_session, admin, admin_org_id):
    assert client.get("/auth/invitations/not-a-real-token").status_code == 404

    expired = _invite(client, admin, admin_org_id, email="late@example.com").json()
    row = db_session.query(OrganizationInvitation).filter(OrganizationInvitation.email == "late@example.com").one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.flush()
    assert client.get(f"/auth/invitations/{expired['invite_token']}").status_code == 410

    cancelled = _invite(client, admin, admin_org_id, email="dropped@example.com").json()
    out = client.post(f"/organizations/{admin_org_id}/invitations/{cancelled['invitation_id']}/cancel", headers=admin)
    assert out.status_code == 200 and out.json()["status"] == "cancelled"
    assert client.get(f"/auth/invitations/{cancelled['invite_token']}").status_code == 410


def test_only_staff_roles_are_invited_and_the_password_rules_apply(client, admin, admin_org_id):
    assert _invite(client, admin, admin_org_id, role="viewer").status_code == 422
    assert _invite(client, admin, admin_org_id, role="superuser").status_code == 422
    token = _invite(client, admin, admin_org_id, email="weak@example.com").json()["invite_token"]
    weak = client.post(f"/auth/invitations/{token}/accept", json={"username": "weak_vet", "password": "short"})
    assert weak.status_code == 422


def test_one_open_invitation_per_email(client, admin, admin_org_id):
    assert _invite(client, admin, admin_org_id, email="twice@example.com").status_code == 201
    assert _invite(client, admin, admin_org_id, email="twice@example.com").status_code == 409


def test_guessing_invitation_links_is_throttled(client):
    statuses = [client.get(f"/auth/invitations/guess-{n}").status_code for n in range(11)]
    assert statuses == [404] * 10 + [429]


# ── FR1.22: administrators hear about lockouts ───────────────────────────────────────────────────────────────────────

def test_administrators_see_accounts_locked_today(client, db_session, admin, admin_org_id, staff):
    db_session.add(AuditEvent(event_type=AUTH_ACCOUNT_LOCKED, outcome="denied", actor_user_id=staff.user_id,
                              organization_id=admin_org_id, actor_label=staff.username))
    db_session.flush()
    alerts = client.get("/dashboard/alerts", headers=admin).json()["alerts"]
    assert [a["detail"] for a in alerts if a["metric_key"] == "accounts_locked"] == [
        "1 account was locked after repeated failed sign-ins in the last 24 hours. Settings › Users unlocks an account; "
        "the audit log shows the attempts."]
    add_user(db_session, admin_org_id, "alert_researcher", "researcher")
    research = client.get("/dashboard/alerts", headers=headers(login(client, "alert_researcher"))).json()["alerts"]
    assert not [a for a in research if a["metric_key"] == "accounts_locked"]


# ── P7: the published database password is in no tracked file ───────────────────────────────────────────────────────

def test_no_tracked_code_carries_the_published_database_password():
    root = Path(__file__).resolve().parents[3]
    listed = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True)
    if listed.returncode != 0:
        pytest.skip("not a git checkout")
    published = "ovulite_dev_" + "password"  # split, so this file does not hold it either
    carriers = [name for name in listed.stdout.splitlines()
                if not name.endswith(".md") and (root / name).is_file()
                and published in (root / name).read_text(encoding="utf-8", errors="ignore")]
    assert carriers == []
