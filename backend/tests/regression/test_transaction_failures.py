"""Referential integrity holds after every tested transaction failure (SRS REL-7; Phase 2 step 30).

Each write below is run with a failure injected at its first flush, then its second, and so on until it runs through,
then likewise at its first database COMMIT, its second, and so on; the database is put back as it was after each run
that went through. After every failure the answer is a plain 500 or 503 naming nothing inside, every table holds
exactly the rows it held before (a write that commits part of its work before failing is caught here), and the
database's own foreign-key and integrity checks find nothing; the same write then succeeds. The app runs as in
production: a session per request, closed after it, on a database of its own with foreign keys enforced (the shared
test session cannot show a rollback).
"""
import shutil
import sqlite3
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from tests.et_numbers import next_et_number

TODAY = date.today()


class Fault:
    """Raises at the n-th flush of a request, or at its n-th database COMMIT, once armed."""

    def __init__(self):
        self.arm()

    def arm(self, at_flush=None, at_commit=None):
        self.at_flush, self.at_commit, self.flushes, self.commits, self.fired = at_flush, at_commit, 0, 0, None

    def after_flush(self, session, context):
        self.flushes += 1
        if self.flushes == self.at_flush and self.fired is None:
            self.fired = "flush"
            raise RuntimeError("injected failure (REL-7)")

    def wrap_commit(self, dialect):
        """The database's own COMMIT, after every flush of the session's commit, refused as PostgreSQL refuses one: the
        transaction rolled back and an error raised. (Raising from SQLAlchemy's commit event instead leaves the
        driver's transaction open and the pool does not reset it, which no database does.)"""
        original = dialect.do_commit

        def do_commit(dbapi_connection):
            self.commits += 1
            if self.commits == self.at_commit and self.fired is None:
                self.fired = "commit"
                dbapi_connection.rollback()
                raise sqlite3.OperationalError("injected failure at commit (REL-7)")
            original(dbapi_connection)

        dialect.do_commit = do_commit


@pytest.fixture
def isolated(tmp_path):
    database = tmp_path / "rel7.db"
    engine = create_engine(f"sqlite:///{database.as_posix()}", connect_args={"check_same_thread": False})
    engine.database_file = database

    @event.listens_for(engine, "connect")
    def _foreign_keys(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    local = sessionmaker(bind=engine, autoflush=False)
    fault = Fault()
    event.listen(local, "after_flush", fault.after_flush)
    fault.wrap_commit(engine.dialect)

    def per_request():
        db = local()
        try:
            yield db
        finally:
            db.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = per_request
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            assert client.post("/auth/seed").status_code in (201, 409)
            token = client.post("/auth/login", data={"username": "admin", "password": "ovulite2026"}).json()["access_token"]
            yield client, {"Authorization": f"Bearer {token}"}, engine, fault
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous
        engine.dispose()


def _counts(engine) -> dict[str, int]:
    with engine.connect() as connection:
        return {t.name: connection.execute(select(func.count()).select_from(t)).scalar() for t in Base.metadata.sorted_tables}


def _integrity(engine) -> list:
    with engine.connect() as connection:
        broken = connection.execute(text("PRAGMA foreign_key_check")).fetchall()
        whole = connection.execute(text("PRAGMA integrity_check")).scalar()
    return [*broken, *([] if whole == "ok" else [whole])]


def _run_with_faults(engine, fault, write, expect_status):
    """Fail the write at each of its flushes, then at each of its commits; each time nothing changes, nothing breaks.

    A run with fewer flushes (or commits) than asked for goes through; the database is then put back from the copy
    taken before, and the next kind of failure is tried."""
    snapshot = engine.database_file.with_suffix(".before")
    engine.dispose()
    shutil.copyfile(engine.database_file, snapshot)
    before = _counts(engine)
    tried = []
    for kind in ("flush", "commit"):
        for n in range(1, 60):
            fault.arm(**{f"at_{kind}": n})
            response = write()
            if fault.fired is None:  # fewer than n: the write went through; undo it
                engine.dispose()
                shutil.copyfile(snapshot, engine.database_file)
                break
            tried.append(f"{kind} {n}")
            # A refused commit is a database error: 503 "database unavailable" or the generic 500, never a success.
            assert response.status_code in (500, 503), (tried[-1], response.status_code, response.text[:200])
            assert "injected" not in response.text and response.json().get("request_id")
            assert _counts(engine) == before, f"rows left behind after a failure at {tried[-1]}"
            assert _integrity(engine) == []
    fault.arm()
    assert _counts(engine) == before
    done = write()
    assert done.status_code == expect_status, done.text[:300]
    assert _integrity(engine) == []
    assert any(t.startswith("flush") for t in tried) and any(t.startswith("commit") for t in tried), tried
    return done.json() if done.content else None


def _setup_transfer(client, h, embryo=True):
    recipient = client.post("/recipients/", headers=h, json={"tag_id": f"REL7-{next_et_number()}"}).json()["recipient_id"]
    body = {"et_number": next_et_number(), "et_date": (TODAY - timedelta(days=40)).isoformat(), "recipient_id": recipient}
    if embryo:
        body["embryo_id"] = client.post("/embryos/", headers=h, json={"origin": "Brought in",
                                                                      "stage": 7, "grade": 1, "status": "Transferable", "fresh_or_frozen": "Fresh"}).json()["embryo_id"]
    return body


def test_a_new_transfer_and_its_embryo(isolated):
    client, h, engine, fault = isolated
    body = _setup_transfer(client, h)
    made = _run_with_faults(engine, fault, lambda: client.post("/transfers/", headers=h, json=body), 201)
    assert client.get(f"/embryos/{body['embryo_id']}", headers=h).json()["status"] == "Transferred"
    assert made["et_number"] == body["et_number"]


def test_a_corrected_transfer_and_its_correction(isolated):
    client, h, engine, fault = isolated
    t = client.post("/transfers/", headers=h, json=_setup_transfer(client, h, embryo=False)).json()
    moved = (TODAY - timedelta(days=41)).isoformat()
    _run_with_faults(engine, fault, lambda: client.put(f"/transfers/{t['transfer_id']}", headers=h,
                                                       json={"et_date": moved}, params={"reason": "typed a day late"}),
                     200)
    assert client.get(f"/transfers/{t['transfer_id']}/corrections", headers=h).status_code in (200, 404)


def test_a_voided_transfer_frees_its_embryo(isolated):
    client, h, engine, fault = isolated
    body = _setup_transfer(client, h)
    t = client.post("/transfers/", headers=h, json=body).json()
    _run_with_faults(engine, fault, lambda: client.delete(f"/transfers/{t['transfer_id']}", headers=h,
                                                          params={"reason": "entered twice by mistake"}), 204)
    assert client.get(f"/embryos/{body['embryo_id']}", headers=h).json()["status"] != "Transferred"


def test_a_pregnancy_check(isolated):
    client, h, engine, fault = isolated
    t = client.post("/transfers/", headers=h, json=_setup_transfer(client, h, embryo=False)).json()
    day = (TODAY - timedelta(days=5)).isoformat()
    _run_with_faults(engine, fault, lambda: client.post(f"/vet/transfers/{t['transfer_id']}/pregnancy-checks", headers=h,
                                                        json={"check_date": day, "result": "Pregnant",
                                                              "method": "Ultrasound"}), 201)


def test_a_pooled_session_and_its_donors(isolated):
    client, h, engine, fault = isolated
    donors = [client.post("/donors/", headers=h, json={"tag_id": f"REL7-D{n}-{next_et_number()}"}).json()["donor_id"]
              for n in range(2)]
    made = _run_with_faults(engine, fault, lambda: client.post("/opu-sessions/", headers=h, json={
        "donor_ids": donors, "opu_date": (TODAY - timedelta(days=20)).isoformat()}), 201)
    assert made["pooled"] is True


def test_fresh_embryos_recorded_together(isolated):
    client, h, engine, fault = isolated
    donor = client.post("/donors/", headers=h, json={"tag_id": f"REL7-F-{next_et_number()}"}).json()["donor_id"]
    opu_day = TODAY - timedelta(days=20)
    session = client.post("/opu-sessions/", headers=h, json={"donor_id": donor, "opu_date": opu_day.isoformat()}).json()
    ivm = client.post(f"/lab/opu-sessions/{session['opu_id']}/ivm-batches", headers=h,
                      json={"ivm_date": opu_day.isoformat()}).json()
    batch = client.post("/ivf-batches/", headers=h, json={"opu_id": session["opu_id"], "ivm_batch_id": ivm["ivm_batch_id"],
                                                          "ivf_date": (opu_day + timedelta(days=1)).isoformat()}).json()
    embryos = {"embryos": [{"stage": 7, "grade": 1, "status": "Transferable"}, {"stage": 6, "grade": 2},
                           {"stage": 5, "grade": 3}]}
    made = _run_with_faults(engine, fault, lambda: client.post(f"/lab/ivf-batches/{batch['ivf_batch_id']}/embryos",
                                                               headers=h, json=embryos), 201)
    assert len(made) == 3


def test_an_import_of_several_rows(isolated):
    client, h, engine, fault = isolated
    headers = "et_number,et_date,recipient_tag,farm_location,embryo_stage,embryo_grade"
    rows = "\n".join(f"{next_et_number()},{(TODAY - timedelta(days=30)).isoformat()},REL7-I{n}-{next_et_number()},Farm R,6,1"
                     for n in range(3))
    preview = client.post("/intake/preview", headers=h, json={
        "filename": "rel7.csv", "csv_text": f"{headers}\n{rows}\n", "mapping": {k: k for k in headers.split(",")},
        "source_type": "real_internal", "source_reference": "REL-7 fixture"}).json()
    made = _run_with_faults(engine, fault, lambda: client.post(f"/intake/batches/{preview['batch_id']}/commit",
                                                               headers=h), 200)
    assert made["inserted"] == 3


def test_a_grading_result_and_its_image(isolated, monkeypatch):
    from tests.regression.test_grading_provenance import ANSWER, StandIn, _png

    monkeypatch.setattr("app.api.grading._answer", lambda image_bytes: (StandIn(), dict(ANSWER)))
    client, h, engine, fault = isolated
    made = _run_with_faults(engine, fault, lambda: client.post("/grade/embryo", headers=h,
                                                               files={"image": ("e.png", _png(), "image/png")}), 200)
    assert made["assessment_id"] and made["image_id"]
