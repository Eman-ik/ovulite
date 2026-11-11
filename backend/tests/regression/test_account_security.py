"""Regression: no lockout, no forced change after a reset, and no way to change one's own password (PLAN step 1.1).

QA on 1 November 2026: a correct sign-in succeeded after six wrong passwords. SRS FR1.6: five consecutive failures lock
the account; BR1.6: it unlocks after a configurable period (default 15 minutes) or when an administrator unlocks it.
FR1.10: after an administrator's reset, the user sets a new password at the next sign-in. FR1.21: a password change ends
the user's other sessions. Migration 019_account_security, adapted from integration/inshal (`5f175c8`, `307d1ee`).
"""
from datetime import datetime, timedelta, timezone

from app.api.auth import LOCKED_MESSAGE, LOCKOUT_ATTEMPTS
from app.models import AuditEvent
from app.models.user import User

from .two_organizations import PASSWORD, add_user, headers

NEW = "Fresh-Pasture-2026"
FINAL = "Second-Calving-2027"


def sign_in(client, username, password=PASSWORD):
    return client.post("/auth/login", data={"username": username, "password": password})


def fail(client, username, times):
    for _ in range(times):
        response = sign_in(client, username, "wrong-password-0")
        assert response.status_code == 401, response.text


def test_five_failures_lock_the_account_even_for_the_right_password(client, db_session, admin_org_id, monkeypatch):
    # Sign-in events are written on the application's own session factory, which the test transaction cannot see, so
    # the calls are captured instead.
    events = []
    monkeypatch.setattr("app.api.auth.record_auth", lambda _factory, event, **kw: events.append((event, kw["outcome"])))
    add_user(db_session, admin_org_id, "lock_me", "embryologist")
    fail(client, "lock_me", LOCKOUT_ATTEMPTS)
    locked = sign_in(client, "lock_me")
    assert (locked.status_code, locked.json()["detail"]) == (403, LOCKED_MESSAGE)
    assert events.count(("auth.account.locked", "denied")) == 1
    assert events.count(("auth.login.failure", "failure")) == LOCKOUT_ATTEMPTS
    assert events[-1] == ("auth.login.failure", "denied"), "the attempt during the lock is recorded as refused"


def test_an_unknown_username_is_never_reported_locked(client):
    fail(client, "nobody_here", LOCKOUT_ATTEMPTS + 2)


def test_a_successful_sign_in_ends_the_run_of_failures(client, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "nearly", "veterinarian")
    fail(client, "nearly", LOCKOUT_ATTEMPTS - 1)
    assert sign_in(client, "nearly").status_code == 200
    fail(client, "nearly", LOCKOUT_ATTEMPTS - 1)
    assert sign_in(client, "nearly").status_code == 200, "four and four are not five in a row"


def test_the_lock_ends_after_its_period(client, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "waits", "researcher")
    fail(client, "waits", LOCKOUT_ATTEMPTS)
    user = db_session.query(User).filter_by(username="waits").one()
    db_session.refresh(user)
    assert user.locked_until is not None
    user.locked_until = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    assert sign_in(client, "waits").status_code == 200


def test_an_administrator_unlocks_an_account(client, db_session, admin_org_id, auth_headers):
    user_id = add_user(db_session, admin_org_id, "unlock_me", "embryologist").user_id
    fail(client, "unlock_me", LOCKOUT_ATTEMPTS)
    listed = client.get(f"/admin/users/{user_id}", headers=auth_headers).json()
    assert listed["locked_until"] is not None
    unlocked = client.post(f"/admin/users/{user_id}/unlock", headers=auth_headers)
    assert (unlocked.status_code, unlocked.json()["locked_until"]) == (200, None)
    assert sign_in(client, "unlock_me").status_code == 200
    assert db_session.query(AuditEvent).filter_by(event_type="admin.user.unlocked", target_id=str(user_id)).count() == 1


def test_after_an_administrators_reset_the_user_sets_a_new_password(client, db_session, admin_org_id, auth_headers):
    user_id = add_user(db_session, admin_org_id, "was_reset", "embryologist").user_id
    assert client.post(f"/admin/users/{user_id}/password", headers=auth_headers,
                       json={"new_password": NEW}).status_code == 204

    signed_in = sign_in(client, "was_reset", NEW)
    assert (signed_in.status_code, signed_in.json()["must_change_password"]) == (200, True)
    temporary = headers(signed_in.json())
    refused = client.get("/transfers/", headers=temporary)
    assert (refused.status_code, refused.json()["detail"]) == (403, "Set a new password before continuing.")
    assert client.get("/auth/me", headers=temporary).json()["must_change_password"] is True

    changed = client.post("/auth/change-password", headers=temporary,
                          json={"current_password": NEW, "new_password": FINAL})
    assert (changed.status_code, changed.json()["must_change_password"]) == (200, False), changed.text
    assert client.get("/transfers/", headers=headers(changed.json())).status_code == 200
    assert client.get("/auth/me", headers=temporary).status_code == 401, "the temporary session is over"


def test_changing_ones_password_ends_the_other_sessions(client, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "two_devices", "veterinarian")
    laptop = headers(sign_in(client, "two_devices").json())
    phone = headers(sign_in(client, "two_devices").json())

    changed = client.post("/auth/change-password", headers=laptop,
                          json={"current_password": PASSWORD, "new_password": FINAL})
    assert changed.status_code == 200, changed.text
    assert client.get("/auth/me", headers=phone).status_code == 401
    assert client.get("/auth/me", headers=laptop).status_code == 401
    assert client.get("/auth/me", headers=headers(changed.json())).status_code == 200
    assert sign_in(client, "two_devices").status_code == 401
    assert sign_in(client, "two_devices", FINAL).status_code == 200
    assert db_session.query(AuditEvent).filter_by(event_type="auth.password.changed").count() == 1


def test_a_password_change_is_checked(client, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "careful", "researcher")
    session = headers(sign_in(client, "careful").json())
    attempt = lambda current, new: client.post("/auth/change-password", headers=session,
                                               json={"current_password": current, "new_password": new})
    assert attempt("not-my-password", FINAL).status_code == 400
    weak = attempt(PASSWORD, "short")
    assert (weak.status_code, weak.json()["detail"]) == (422, "Password must be at least 10 characters")
    assert attempt(PASSWORD, PASSWORD).status_code == 422
    assert attempt(PASSWORD, FINAL).status_code == 200


def test_a_viewer_can_change_their_own_password(client, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "prospect", "viewer")
    session = headers(sign_in(client, "prospect").json())
    changed = client.post("/auth/change-password", headers=session,
                          json={"current_password": PASSWORD, "new_password": FINAL})
    assert changed.status_code == 200, changed.text
