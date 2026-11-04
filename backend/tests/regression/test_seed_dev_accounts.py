"""Regression: the two old seed scripts never reached the configured database.

seed_admin.py forced the SQLite fallback file, and seed_roles_local.py handed a SQLite address to the PostgreSQL driver
and failed at once. The documentation still sent people to them. One script now adds the development logins.
"""
import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest

from app.auth.security import hash_password, verify_password
from app.models import User
from scripts.seed_dev_accounts import ACCOUNTS, PASSWORD, seed

BACKEND = Path(__file__).resolve().parents[2]


def test_every_development_login_is_added_and_can_sign_in(client, db_session):
    added = seed(db_session)
    assert set(added) == {"admin", *(username for username, _, _ in ACCOUNTS)}
    for username, role, _ in ACCOUNTS:
        login = client.post("/auth/login", data={"username": username, "password": PASSWORD})
        assert login.status_code == 200, f"{username}: {login.text}"
        me = client.get("/auth/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
        assert me.json()["role"] == role


def test_seeding_again_adds_nothing_and_keeps_changed_passwords(db_session):
    seed(db_session)
    account = db_session.query(User).filter_by(username="test_vet").one()
    account.password_hash = hash_password("Changed!Pass-2026")
    db_session.commit()
    assert seed(db_session) == []
    db_session.refresh(account)
    assert verify_password("Changed!Pass-2026", account.password_hash)


def test_production_is_refused():
    env = {**os.environ, "ENVIRONMENT": "production", "SECRET_KEY": secrets.token_hex(32)}
    result = subprocess.run([sys.executable, "scripts/seed_dev_accounts.py"], cwd=BACKEND, env=env,
                            capture_output=True, text=True, timeout=300)
    assert result.returncode != 0
    assert "Refusing to add logins" in result.stderr


@pytest.mark.parametrize("name", ["seed_admin.py", "seed_roles_local.py", "scripts/repair_local_sqlite_schema.py"])
def test_the_old_scripts_are_gone(name):
    assert not (BACKEND / name).exists()
