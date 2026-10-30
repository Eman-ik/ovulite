"""The three legacy CSV loaders are retired, and nothing may mix demo or stale rows into real imported data.

ingest_et_data.py and load_all_data.py read stale exports (482 of the workbook's 931 transfers); load_all_data.py
and load_csv_files.py also loaded the synthetic New_Records file as real transfers. Demo seeding invents values
around existing records. Each would sit beside the imported records with nothing to tell them apart.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

from app.models import IntakeBatch, Organization
from app.services.real_data_guard import RealDataPresent, real_import_count, refuse_if_real_data
from scripts import ingest_et_data

REPO = Path(__file__).resolve().parents[3]


def load_root_script(name):
    spec = importlib.util.spec_from_file_location(name, REPO / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("main", [
    lambda: ingest_et_data.main(),
    lambda: load_root_script("load_all_data").main(),
    lambda: load_root_script("load_csv_files").main(),
])
def test_legacy_loaders_refuse_to_run(main):
    with pytest.raises(SystemExit) as exited:
        main()
    assert "Retired" in str(exited.value.code)
    assert "import_ovulite_datasets.py" in str(exited.value.code)


def add_batch(db_session, status, source_type):
    org = Organization(name=f"Guard {status} {source_type}", slug=f"guard-{status}-{source_type}".replace("_", "-"))
    db_session.add(org)
    db_session.flush()
    db_session.add(IntakeBatch(batch_id=f"{status[:8]}-{source_type[:20]}", filename="x.csv", raw_csv="a\n",
                               checksum=f"{status}{source_type}", source_type=source_type, source_reference="test",
                               mapping={}, report={}, status=status, created_by="test",
                               organization_id=org.organization_id))
    db_session.flush()


def test_only_committed_real_imports_count(db_session):
    assert real_import_count(db_session) == 0
    add_batch(db_session, "preview", "real_internal")
    add_batch(db_session, "committed", "synthetic_demo")
    assert real_import_count(db_session) == 0
    refuse_if_real_data(db_session, "Demo seeding")  # nothing real yet: allowed
    add_batch(db_session, "committed", "real_internal")
    assert real_import_count(db_session) == 1


def test_seeding_and_legacy_loading_refuse_real_data(db_session, tmp_path):
    add_batch(db_session, "committed", "real_internal")
    with pytest.raises(RealDataPresent, match="Demo seeding refused"):
        refuse_if_real_data(db_session, "Demo seeding")
    csv_path = tmp_path / "et.csv"
    csv_path.write_text("# ET,ET Date\n1,2025-06-01\n", encoding="utf-8")
    with pytest.raises(RealDataPresent, match="Legacy ET Data loading refused"):
        ingest_et_data.ingest_et_data(str(csv_path), db_session, commit=False)


class FakePostgres:
    """A psycopg2-shaped connection whose database holds one committed real import batch."""

    def __init__(self):
        self.answers, self.closed = [(True,), (1,)], False

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql):
        pass

    def fetchone(self):
        return self.answers.pop(0)

    def rollback(self):
        pass

    def close(self):
        self.closed = True


def test_demo_seeder_refuses_before_writing(monkeypatch):
    from scripts import seed_demo_data
    fake = FakePostgres()
    monkeypatch.setattr(seed_demo_data.psycopg2, "connect", lambda dsn: fake)
    monkeypatch.setattr(seed_demo_data, "Seeder", lambda *a, **k: pytest.fail("Seeder built despite real data"))
    monkeypatch.setattr(sys, "argv", ["seed_demo_data.py", "--database-url", "postgresql://u:p@127.0.0.1:1/x"])
    with pytest.raises(SystemExit) as exited:
        seed_demo_data.main()
    assert "Demo seeding refused" in str(exited.value.code)
    assert fake.closed
