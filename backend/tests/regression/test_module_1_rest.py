"""Regression: the rest of Module 1 (SRS FR1.10, FR1.23, FR1.24, FR1.26; migration 057, DEC-153)."""
import datetime as dt
import re

import pytest

from app.api import auth
from app.auth import view_as
from app.models import AccountLink, AuditEvent, Donor, OrganizationMembership, User
from app.services import account_links, mailer

from .two_organizations import PASSWORD, add_user, headers, login

NEW = "Another!Pass-2026"


# ── FR1.26: view as a role ──

@pytest.fixture
def seen_as(auth_headers):
    return lambda role: {**auth_headers, view_as.HEADER: role}


def test_fr1_26_an_administrator_sees_exactly_what_the_role_sees(client, seen_as, auth_headers):
    me = client.get("/auth/me", headers=seen_as("veterinarian")).json()
    assert (me["role"], me["viewing_as"], me["username"]) == ("veterinarian", "veterinarian", "admin")
    assert client.get("/auth/me", headers=auth_headers).json()["viewing_as"] is None
    asked = lambda role, path: client.get(path, headers=seen_as(role)).status_code  # noqa: E731
    assert asked("veterinarian", "/transfers/") == 200 and asked("veterinarian", "/opu-sessions/") == 403 and asked("veterinarian", "/admin/users") == 403
    assert asked("embryologist", "/opu-sessions/") == 200 and asked("researcher", "/transfers/") == 403 and asked("viewer", "/transfers/") == 403
    assert asked("viewer", "/viewer/results") == 200
    home = lambda role: client.get("/dashboard/home", headers=seen_as(role)).json()  # noqa: E731
    assert home("embryologist") != home("veterinarian")


def test_fr1_26_nothing_can_be_changed_while_viewing(client, seen_as, auth_headers, db_session, admin_org_id):
    for method, path, body in (("POST", "/donors/", {"tag_id": "VIEW-AS"}), ("POST", "/recipients/", {"tag_id": "VIEW-AS"}), ("POST", "/auth/change-password", {"current_password": "x", "new_password": NEW})):
        refused = client.request(method, path, headers=seen_as("embryologist"), json=body)
        assert refused.status_code == 403 and "nothing can be changed" in refused.json()["detail"], (path, refused.text)
    assert db_session.query(Donor).filter_by(tag_id="VIEW-AS").count() == 0
    # A read that tried to write would be refused by the flush itself.
    db_session.info["viewing_as"] = "embryologist"
    db_session.add(Donor(organization_id=admin_org_id, tag_id="VIEW-AS-2"))
    with pytest.raises(Exception) as refused:
        db_session.flush()
    assert getattr(refused.value, "status_code", None) == 403
    db_session.expunge_all()
    client.get("/auth/me", headers=auth_headers)  # the administrator's own next request writes again
    assert client.post("/donors/", headers=auth_headers, json={"tag_id": "VIEW-AS-3"}).status_code == 201


def test_fr1_26_each_use_is_audited_and_only_an_administrators(client, auth_headers, db_session, admin_org_id):
    assert client.post("/auth/view-as", headers=auth_headers, json={"role": "researcher"}).status_code == 200
    assert client.post("/auth/view-as", headers={**auth_headers, view_as.HEADER: "researcher"}, json={"role": None}).status_code == 200  # ending works while viewing
    said = [e.message for e in db_session.query(AuditEvent).filter_by(event_type="auth.view_as").order_by(AuditEvent.audit_id)]
    assert said == ["Viewing as researcher", "Stopped viewing as another role"]
    add_user(db_session, admin_org_id, "view_vet", "veterinarian")
    vet = headers(login(client, "view_vet"))
    assert client.post("/auth/view-as", headers=vet, json={"role": "researcher"}).status_code == 403
    assert client.get("/auth/me", headers={**vet, view_as.HEADER: "researcher"}).status_code == 403
    assert client.get("/auth/me", headers={**auth_headers, view_as.HEADER: "admin"}).status_code == 422


# ── FR1.10, FR1.24: emailed links ──

@pytest.fixture
def post(monkeypatch):
    for name, value in (("OVULITE_SMTP_HOST", "mail.test"), ("OVULITE_SMTP_FROM", "ovulite@example.org"), ("OVULITE_APP_URL", "https://app.example.org")):
        monkeypatch.setenv(name, value)
    sent = []
    monkeypatch.setattr(mailer, "send", lambda to, subject, text: sent.append((to, subject, text)))
    return sent


def token_in(message):
    return re.search(r"#(\S+)", message[2]).group(1)


def test_fr1_10_a_reset_link_works_once_and_ends_every_session(client, post, db_session, admin_org_id):
    user = add_user(db_session, admin_org_id, "forgot_vet", "veterinarian")
    user.email = "forgot@example.org"
    db_session.flush()
    before = headers(login(client, "forgot_vet"))
    assert client.get("/public/options").json()["password_reset"] is True
    for address in ("FORGOT@example.org", "nobody@example.org"):
        asked = client.post("/auth/forgot-password", json={"email": address})
        assert asked.status_code == 202 and "If an account has this address" in asked.json()["message"]  # the same answer either way
    assert [m[0] for m in post] == ["forgot@example.org"] and "https://app.example.org/reset-password#" in post[0][2]
    token = token_in(post[0])
    assert db_session.query(AccountLink).one().token_digest != token  # only its digest is kept
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "short"}).status_code == 422
    assert client.post("/auth/reset-password", json={"token": token, "new_password": NEW}).status_code == 200
    assert client.post("/auth/reset-password", json={"token": token, "new_password": NEW}).status_code == 410  # once
    assert client.get("/auth/me", headers=before).status_code == 401
    assert client.post("/auth/login", data={"username": "forgot_vet", "password": NEW}).status_code == 200
    assert client.post("/auth/login", data={"username": "forgot_vet", "password": PASSWORD}).status_code == 401
    assert {e.event_type for e in db_session.query(AuditEvent).filter(AuditEvent.event_type.like("auth.password_reset%"))} == {"auth.password_reset_requested", "auth.password_reset"}


def test_fr1_10_an_old_or_replaced_link_is_refused(client, post, db_session, admin_org_id):
    user = add_user(db_session, admin_org_id, "late_vet", "veterinarian")
    user.email = "late@example.org"
    db_session.flush()
    for _ in range(2):
        client.post("/auth/forgot-password", json={"email": "late@example.org"})
    assert client.post("/auth/reset-password", json={"token": token_in(post[0]), "new_password": NEW}).status_code == 410  # replaced by the second
    db_session.query(AccountLink).update({"expires_at": dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)})
    db_session.flush()
    assert client.post("/auth/reset-password", json={"token": token_in(post[1]), "new_password": NEW}).status_code == 410
    assert account_links.RESET_MINUTES == 60


def test_fr1_10_without_an_email_service_nothing_is_offered(client):
    assert client.get("/public/options").json()["password_reset"] is False
    assert client.post("/auth/forgot-password", json={"email": "a@example.org"}).status_code == 404


def test_fr1_24_a_sign_up_reaches_the_queue_once_its_address_is_confirmed(client, post, auth_headers, db_session):
    body = {"username": "new@example.org", "email": "new@example.org", "password": NEW, "full_name": "New", "signup_reason": "We want embryos"}
    assert client.post("/auth/register", json=body).status_code == 201
    queue = lambda: [u["username"] for u in client.get("/admin/users", headers=auth_headers, params={"approval_status": "pending"}).json()["items"]]  # noqa: E731
    assert queue() == []
    waiting = client.post("/auth/login", data={"username": "new@example.org", "password": NEW})
    assert waiting.status_code == 403 and "Confirm your email address" in waiting.json()["detail"]
    user = db_session.query(User).filter_by(username="new@example.org").one()
    assert user.signup_reason == "We want embryos"
    assert client.post(f"/admin/users/{user.user_id}/approve", headers=auth_headers).status_code in (400, 409)
    assert client.post("/auth/confirm-email", json={"token": token_in(post[0])}).status_code == 200
    assert queue() == ["new@example.org"]
    assert client.post("/auth/confirm-email", json={"token": token_in(post[0])}).status_code == 410


def test_fr1_24_a_sign_up_whose_email_could_not_be_sent_still_waits_with_its_reason(client, post, auth_headers, db_session, monkeypatch):
    def fails(*_):
        raise mailer.NotSent
    monkeypatch.setattr(mailer, "send", fails)
    body = {"username": "mail@example.org", "email": "mail@example.org", "password": NEW, "full_name": "Mail", "signup_reason": "A reason"}
    assert client.post("/auth/register", json=body).status_code == 201
    row = db_session.query(OrganizationMembership).join(User, User.user_id == OrganizationMembership.user_id).filter(User.username == "mail@example.org").one()
    assert row.status == "pending" and db_session.query(User).filter_by(username="mail@example.org").one().signup_reason == "A reason"


# ── FR1.23: a Google account's sign-up ──

def test_fr1_23_a_google_account_gives_its_contact_and_reason_and_waits(client, auth_headers, monkeypatch, db_session):
    monkeypatch.setattr(auth, "GOOGLE_CLIENT_ID", "client")
    monkeypatch.setattr(auth.google_id_token, "verify_oauth2_token", lambda *a: {"email": "g@example.org", "email_verified": True, "name": "G"})
    first = client.post("/auth/google", json={"token": "t"})
    assert first.status_code == 409 and first.json()["detail"]["code"] == "google_details_required"
    assert db_session.query(User).filter_by(email="g@example.org").count() == 0  # nothing is made until it is finished
    whole = {"token": "t", "phone": "0300-1234567", "business_name": "Farm", "signup_reason": "We want embryos"}
    for missing in ("phone", "business_name", "signup_reason"):
        assert client.post("/auth/google/sign-up", json={**whole, missing: "  "}).status_code == 422
    assert client.post("/auth/google/sign-up", json=whole).status_code == 201
    row = client.get("/admin/users", headers=auth_headers, params={"approval_status": "pending"}).json()["items"][0]
    assert (row["username"], row["phone"], row["business_name"], row["signup_reason"]) == ("g@example.org", "0300-1234567", "Farm", "We want embryos")
    waiting = client.post("/auth/google", json={"token": "t"})
    assert waiting.status_code == 403 and "waiting for an administrator" in waiting.json()["detail"]
    monkeypatch.setenv("OVULITE_PUBLIC_SIGNUP", "false")
    assert client.post("/auth/google/sign-up", json=whole).status_code == 403
