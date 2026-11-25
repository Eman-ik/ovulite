"""Regression: a visitor needs no account (owner, 25 November; SRS FR1.25, SEC-14, SEC-17, REL-9; migration 055, DEC-150).

The public results page takes a visitor's name, email, number and question; an administrator sees it in Messages, answers
by WhatsApp or email and marks it handled. Sign-up and a viewer's sign-in are closed unless OVULITE_PUBLIC_SIGNUP opens them.
"""
import pytest

from app.api.outsider import phone_with_country
from app.models import AuditEvent, PublicInquiry, User

from .two_organizations import PASSWORD, add_user, headers, login

ASK = {"name": "Ali Farm", "email": "Ali@Example.com", "phone": "0300-1234567", "message": "How many heifers can you take?"}


def test_fr1_25_a_visitor_asks_with_no_account_and_the_administrator_handles_it(client, auth_headers, db_session, admin_org_id):
    sent = client.post("/public/inquiries", json=ASK)
    assert sent.status_code == 201 and sent.json() == {"received": True}, sent.text  # nothing about the record comes back
    row = db_session.query(PublicInquiry).one()
    assert (row.name, row.email, row.phone, row.status, row.organization_id) == (
        "Ali Farm", "ali@example.com", "+923001234567", "Open", admin_org_id)

    assert client.get("/consultations/inquiries").status_code == 401
    vet = add_user(db_session, admin_org_id, "ask_vet", "veterinarian")
    assert client.get("/consultations/inquiries", headers=headers(login(client, vet.username))).status_code == 403
    listed = client.get("/consultations/inquiries", headers=auth_headers).json()
    assert [(q["name"], q["phone"], q["status"]) for q in listed] == [("Ali Farm", "+923001234567", "Open")]

    home = client.get("/dashboard/home", headers=auth_headers).json()
    assert next(i for i in home["items"] if i["key"] == "messages_waiting")["value"] == 1
    bell = client.get("/dashboard/alerts", headers=auth_headers).json()["alerts"]
    assert [(a["title"], a["link"]) for a in bell if a["metric_key"] == "messages_waiting"] == [("1 message from visitors", "/messages")]

    handled = client.patch(f"/consultations/inquiries/{row.inquiry_id}", headers=auth_headers, json={"status": "Handled"})
    assert handled.status_code == 200 and handled.json()["handled_by"] and handled.json()["handled_at"], handled.text
    assert next(i for i in client.get("/dashboard/home", headers=auth_headers).json()["items"] if i["key"] == "messages_waiting")["value"] == 0
    assert db_session.query(AuditEvent).filter_by(target_type="public_inquiry", target_id=str(row.inquiry_id)).count() == 2  # FR10.3
    assert client.patch("/consultations/inquiries/999999", headers=auth_headers, json={"status": "Handled"}).status_code == 404


@pytest.mark.parametrize("change", [{"name": ""}, {"email": "not an email"}, {"phone": "12345"}, {"phone": "00000000000"},
                                    {"phone": "call me"}, {"phone": ""}, {"message": "  "}, {"role": "admin"}, {"message": "x" * 2001}])
def test_a_question_that_cannot_be_answered_is_refused_and_not_kept(client, db_session, change):
    refused = client.post("/public/inquiries", json={**ASK, **change})
    assert refused.status_code == 422
    if "phone" in change:  # says which number to give
        assert "Give a phone number we can reach" in refused.json()["detail"][0]["msg"]
    assert db_session.query(PublicInquiry).count() == 0


def test_the_same_question_sent_twice_and_an_automatic_sender_leave_one_record(client, db_session, admin_org_id):
    for _ in range(2):
        assert client.post("/public/inquiries", json=ASK).status_code == 201
    assert client.post("/public/inquiries", json={**ASK, "message": "Buy our pills", "website": "http://spam"}).status_code == 201
    assert [q.message for q in db_session.query(PublicInquiry).all()] == [ASK["message"]]


def test_fr1_22_one_address_cannot_fill_the_messages(client, db_session, admin_org_id):
    answers = [client.post("/public/inquiries", json={**ASK, "message": f"Question number {n}"}).status_code for n in range(14)]
    assert answers[:5] == [201] * 5 and answers[-1] == 429
    assert db_session.query(PublicInquiry).count() == answers.count(201)


def test_a_number_is_kept_with_its_country():
    for written in ("0300-1234567", "+92 300 1234567", "0092 300 1234567", "923001234567", "(0300) 123.4567"):
        assert phone_with_country(written) == "+923001234567"
    assert phone_with_country("+1 415 555 0136") == "+14155550136"


def test_sign_up_and_a_viewers_sign_in_are_closed_unless_opened(client, auth_headers, db_session, admin_org_id, monkeypatch):
    viewer = add_user(db_session, admin_org_id, "closed_viewer", "viewer")
    vet = add_user(db_session, admin_org_id, "closed_vet", "veterinarian")
    body = {"username": "late@example.com", "email": "late@example.com", "password": "Prospect!2026x", "full_name": "Late",
            "signup_reason": "We want embryos"}
    sign_in = {"username": viewer.username, "password": PASSWORD}
    assert client.get("/public/options").json() == {"signup": True}
    tokens = client.post("/auth/login", data=sign_in, headers={"X-Ovulite-Refresh-Token": "body"}).json()

    for value in ("", "false", "no"):
        monkeypatch.setenv("OVULITE_PUBLIC_SIGNUP", value)
        assert client.get("/public/options").json() == {"signup": False}
    refused = client.post("/auth/register", json=body)
    assert refused.status_code == 403 and "results page" in refused.json()["detail"]
    assert db_session.query(User).filter_by(username="late@example.com").count() == 0
    refused = client.post("/auth/login", data=sign_in)
    assert refused.status_code == 403 and "do not sign in" in refused.json()["detail"]
    # A wrong password still answers as it always did, so the refusal tells a stranger nothing.
    assert client.post("/auth/login", data={**sign_in, "password": "wrong-Password-1"}).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    assert client.post("/auth/login", data={"username": vet.username, "password": PASSWORD}).status_code == 200
    assert client.get("/public/results").status_code == 200  # open to everyone
    assert client.post("/public/inquiries", json=ASK).status_code == 201
