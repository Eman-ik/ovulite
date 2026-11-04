"""Regression: with no database address, or a wrong one, the backend used to switch to a local SQLite file (REL-11).

It started normally and showed an empty app, with nothing saying why, and the test suite itself wrote to that file on
every run. It must now refuse, in a fresh interpreter, so these tests run with exactly the settings they name.
"""
import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
START_APP = "from fastapi.testclient import TestClient\nfrom app.main import app\nwith TestClient(app):\n    pass"


def run(*args, **env):
    clean = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
    clean.update({"ENVIRONMENT": "test", **env})
    return subprocess.run([sys.executable, *args], cwd=BACKEND, env=clean, capture_output=True, text=True, timeout=300)


def test_no_database_address_refuses_to_start():
    result = run("-c", "import app.database")
    assert result.returncode != 0
    assert "DATABASE_URL is not set" in result.stderr


def test_an_empty_database_address_refuses_to_start():
    result = run("-c", "import app.database", DATABASE_URL="  ")
    assert result.returncode != 0
    assert "DATABASE_URL is not set" in result.stderr


def test_migrations_refuse_without_a_database_address():
    result = run("-m", "alembic", "current")
    assert result.returncode != 0
    assert "DATABASE_URL is not set" in result.stderr


def test_the_docker_host_is_not_replaced_by_sqlite():
    result = run("-c", "from app.database import engine; print(engine.url.get_backend_name(), engine.url.host)",
                 DATABASE_URL="postgresql://someone:something@db:5432/ovulite")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "postgresql db"


def test_an_unreachable_database_refuses_to_start():
    result = run("-c", START_APP, DATABASE_URL="postgresql://someone:something@127.0.0.1:1/ovulite")
    assert result.returncode != 0
    assert "OperationalError" in result.stderr


def test_the_offline_import_dry_run_needs_no_database_address():
    result = run("-c", "import scripts.import_ovulite_datasets")
    assert result.returncode == 0, result.stderr
