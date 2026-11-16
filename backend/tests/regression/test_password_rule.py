"""Regression: sign-up accepted an 8-character password, while staff accounts needed 10 (SRS FR1.9).

FR1.9: at least 10 characters on every path that sets a password, and very common passwords refused, with the reason
shown. Checked on the three paths that exist here: sign-up, an administrator creating an account, and an
administrator's reset. (Changing one's own password is not built yet.)
"""
import pytest

from app.auth.password_policy import COMMON_PASSWORDS, password_problem

GOOD = "Grazing-Heifers-2026"


@pytest.mark.parametrize("password,reason", [
    ("abcd1234", "at least 10 characters"),
    ("123456789", "at least 10 characters"),
    ("Password123", "too common"),
    ("OVULITE2026", "too common"),
    ("x" * 129, "at most 128 characters"),
])
def test_the_rule_names_what_is_wrong(password, reason):
    assert reason in password_problem(password)


def test_every_listed_common_password_is_long_enough_to_need_the_list():
    """A common password shorter than 10 characters already fails on length; listing it would hide that."""
    assert all(len(p) >= 10 and p == p.lower() for p in COMMON_PASSWORDS)


def test_a_good_password_passes():
    assert password_problem(GOOD) is None


@pytest.mark.parametrize("password", ["abcd1234", "password123"])
def test_sign_up_refuses_a_weak_password_with_the_reason(client, password):
    response = client.post("/auth/register", json={"username": "weak@example.com", "password": password,
                                                   "email": "weak@example.com", "signup_reason": "to compare"})
    assert response.status_code == 422
    assert response.json()["detail"] == password_problem(password)
    assert client.post("/auth/register", json={"username": "fine@example.com", "password": GOOD,
                                                "email": "fine@example.com",
                                                "signup_reason": "to compare"}).status_code == 201


@pytest.mark.parametrize("password", ["Short-1", "1234567890"])
def test_an_administrator_cannot_set_a_weak_password(client, auth_headers, password):
    created = client.post("/admin/users", headers=auth_headers,
                          json={"username": "weak_staff", "password": password, "role": "embryologist"})
    assert created.status_code == 422
    assert password_problem(password) in created.text

    made = client.post("/admin/users", headers=auth_headers,
                       json={"username": "good_staff", "password": GOOD, "role": "embryologist"})
    assert made.status_code == 201, made.text
    reset = client.post(f"/admin/users/{made.json()['user_id']}/password", headers=auth_headers,
                        json={"new_password": password})
    assert reset.status_code == 422
    assert password_problem(password) in reset.text
