"""Pressing Save twice, or retrying after a timeout, never creates two records (SRS REL-9; Phase 2 step 31).

Before: every write created what it was sent, so a second press of Save or a retry after a timeout saved the record
twice (an ET number or a tag was refused the second time; an embryo, a check without a date clash or a treatment was
simply saved again). Now a write carries an Idempotency-Key (the browser adds it, src/lib/api.ts): the same key gets the
first answer again and saves nothing; a new key is a new submission. Two presses at the same moment are checked live
on PostgreSQL (tests/e2e/test_double_submission.py).
"""
from datetime import datetime, timedelta, timezone

from app.middleware import idempotency
from app.models.embryo import Embryo
from app.models.submission_key import SubmissionKey
from app.models.user import User
from tests.et_numbers import next_et_number

from .two_organizations import PASSWORD, add_user, headers, login

EMBRYO = {"stage": 7, "grade": 1, "status": "Transferable", "fresh_or_frozen": "Fresh", "origin": "Brought in"}


def _key(name: str) -> str:
    return f"test-{name}-{next_et_number()}"


def _embryos(db):
    db.expire_all()
    return db.query(Embryo).count()


def test_the_same_submission_sent_twice_is_saved_once(client, auth_headers, db_session):
    before, key = _embryos(db_session), _key("twice")
    first = client.post("/embryos/", headers={**auth_headers, "Idempotency-Key": key}, json=EMBRYO)
    again = client.post("/embryos/", headers={**auth_headers, "Idempotency-Key": key}, json=EMBRYO)
    assert first.status_code == again.status_code == 201
    assert again.json()["embryo_id"] == first.json()["embryo_id"] and again.headers["Idempotent-Replayed"] == "true"
    assert "Idempotent-Replayed" not in first.headers
    assert _embryos(db_session) == before + 1


def test_a_new_submission_with_the_same_details_is_saved_again(client, auth_headers, db_session):
    before = _embryos(db_session)
    for name in ("one", "two"):
        assert client.post("/embryos/", headers={**auth_headers, "Idempotency-Key": _key(name)}, json=EMBRYO).status_code == 201
    assert _embryos(db_session) == before + 2
    assert client.post("/embryos/", headers=auth_headers, json=EMBRYO).status_code == 201  # no key: as before


def test_a_refused_write_frees_its_key_for_the_corrected_retry(client, auth_headers, db_session):
    before, key = _embryos(db_session), _key("refused")
    h = {**auth_headers, "Idempotency-Key": key}
    assert client.post("/embryos/", headers=h, json={**EMBRYO, "stage": 99}).status_code == 422
    retried = client.post("/embryos/", headers=h, json={**EMBRYO, "stage": 99})
    assert retried.status_code == 422 and "Idempotent-Replayed" not in retried.headers
    assert client.post("/embryos/", headers=h, json=EMBRYO).status_code == 201
    assert _embryos(db_session) == before + 1


def test_a_key_names_one_request(client, auth_headers):
    key = _key("one-request")
    assert client.post("/embryos/", headers={**auth_headers, "Idempotency-Key": key}, json=EMBRYO).status_code == 201
    other = client.post("/donors/", headers={**auth_headers, "Idempotency-Key": key}, json={"tag_id": f"K-{key}"})
    assert other.status_code == 422 and other.json()["detail"]["code"] == "idempotency_key_reused"
    assert other.json()["request_id"]
    bad = client.post("/embryos/", headers={**auth_headers, "Idempotency-Key": "short"}, json=EMBRYO)
    assert bad.status_code == 422 and bad.json()["detail"]["code"] == "idempotency_key_invalid"


def test_a_delete_sent_twice_answers_as_the_first(client, auth_headers):
    recipient = client.post("/recipients/", headers=auth_headers, json={"tag_id": f"DS-{next_et_number()}"}).json()
    t = client.post("/transfers/", headers=auth_headers, json={
        "et_number": next_et_number(), "et_date": (datetime.now().date() - timedelta(days=40)).isoformat(),
        "recipient_id": recipient["recipient_id"]}).json()
    h, reason = {**auth_headers, "Idempotency-Key": _key("void")}, {"reason": "entered twice by mistake"}
    assert client.delete(f"/transfers/{t['transfer_id']}", headers=h, params=reason).status_code == 204
    again = client.delete(f"/transfers/{t['transfer_id']}", headers=h, params=reason)
    assert again.status_code == 204 and again.headers["Idempotent-Replayed"] == "true"  # not a confusing 404


def test_keys_belong_to_their_user_and_need_a_signed_in_one(client, auth_headers, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "ds_lab", "embryologist")
    db_session.commit()
    lab = headers(login(client, "ds_lab"))
    key, before = _key("users"), _embryos(db_session)
    for h in (auth_headers, lab):
        response = client.post("/embryos/", headers={**h, "Idempotency-Key": key}, json=EMBRYO)
        assert response.status_code == 201 and "Idempotent-Replayed" not in response.headers
    assert _embryos(db_session) == before + 2
    anonymous = client.post("/embryos/", headers={"Idempotency-Key": key}, json=EMBRYO)
    assert anonymous.status_code == 401  # the endpoint's own answer, never a replay
    login_key = _key("login")
    for _ in range(2):  # a sign-in is never replayed: each one gives its own tokens
        signed_in = client.post("/auth/login", data={"username": "ds_lab", "password": PASSWORD},
                                headers={"Idempotency-Key": login_key})
        assert signed_in.status_code == 200 and "Idempotent-Replayed" not in signed_in.headers
    out = client.post("/auth/logout", headers={**headers(signed_in.json()), "Idempotency-Key": _key("logout")})
    assert out.status_code in (200, 204), out.text
    db_session.expire_all()
    assert db_session.query(SubmissionKey).filter(SubmissionKey.path.like("/auth/%")).count() == 0


def test_a_submission_still_being_saved_is_waited_for(client, auth_headers, db_session, monkeypatch):
    monkeypatch.setattr(idempotency, "WAIT_SECONDS", 0.6)
    admin = db_session.query(User).filter_by(username="admin").one()
    key = _key("running")
    db_session.add(SubmissionKey(user_id=admin.user_id, key=key, method="POST", path="/embryos/",
                                 created_at=datetime.now(timezone.utc)))
    db_session.commit()
    before = _embryos(db_session)
    waiting = client.post("/embryos/", headers={**auth_headers, "Idempotency-Key": key}, json=EMBRYO)
    assert waiting.status_code == 409 and waiting.json()["detail"]["code"] == "submission_in_progress"
    assert _embryos(db_session) == before


def test_keys_are_kept_a_day(client, auth_headers, db_session):
    admin = db_session.query(User).filter_by(username="admin").one()
    old = SubmissionKey(user_id=admin.user_id, key=_key("old"), method="POST", path="/embryos/", status_code=201,
                        response_body=b"{}", content_type="application/json",
                        created_at=datetime.now(timezone.utc) - timedelta(days=2),
                        completed_at=datetime.now(timezone.utc) - timedelta(days=2))
    db_session.add(old)
    db_session.commit()
    old_key = old.key
    assert client.post("/embryos/", headers={**auth_headers, "Idempotency-Key": _key("new")}, json=EMBRYO).status_code == 201
    db_session.expire_all()
    assert db_session.query(SubmissionKey).filter_by(key=old_key).count() == 0
