"""
Shared test fixtures for Ovulite backend tests.

This module provides pytest fixtures for:
- Database connections (test database)
- FastAPI test client
- Authentication tokens
- Sample data for testing
"""
import pytest
import os
import tempfile
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

# The API refuses to start without a stated ENVIRONMENT; the suite runs as "test" unless the caller says otherwise.
os.environ.setdefault("ENVIRONMENT", "test")
# Outsiders' sign-up is closed unless a deployment opens it (DEC-150); the suite tests it open, and closed where it says so.
os.environ.setdefault("OVULITE_PUBLIC_SIGNUP", "true")

# Nothing is written outside the repository (DEC-93), not even the system temp folder: every temporary file the suite
# makes, through tempfile or pytest's tmp_path, goes in backend/.test-tmp/ (ignored by git).
SCRATCH = Path(__file__).resolve().parents[1] / ".test-tmp"
SCRATCH.mkdir(exist_ok=True)
tempfile.tempdir = str(SCRATCH)

# The API also refuses to start without a database address. Its own engine serves app start-up and the failed-login
# audit rows, so the suite gives it a throwaway file, whatever the shell says: with dev-env.ps1 loaded, those writes
# would otherwise land in the development database. The fixtures below use TEST_DATABASE_URL.
_app_database = tempfile.TemporaryDirectory(prefix="ovulite-tests-", ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_app_database.name).as_posix()}/app.db"
# Graded and uploaded images (FR6.9, app/services/grading_record.py) go there too, not in the repository's uploads/.
os.environ["OVULITE_UPLOADS_DIR"] = f"{Path(_app_database.name).as_posix()}/uploads"

from app.main import app  # noqa: E402
from app.database import Base, engine as app_engine, get_db  # noqa: E402


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    """pytest's tmp_path inside the repository too, unless the run names its own --basetemp.

    pytest empties its basetemp at the start of a run, so two runs at once would share it: run them one at a time.
    """
    if not config.option.basetemp:
        config.option.basetemp = str(SCRATCH / "pytest")


def pytest_sessionfinish(session, exitstatus):
    """Close the app engine's connections so the throwaway file can be removed (Windows locks open files)."""
    app_engine.dispose()


# Test database URL - use in-memory SQLite for speed or PostgreSQL for production-like tests
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "sqlite:///:memory:"  # Fast in-memory database for unit/integration tests
    # For PostgreSQL: "postgresql://test:test@localhost:5433/ovulite_test"
)


@pytest.fixture(scope="session")
def db_engine():
    """
    Create a test database engine.
    Scope: session (created once per test session)
    """
    if "sqlite" in TEST_DATABASE_URL:
        # SQLite in-memory database - use StaticPool to share across threads
        engine = create_engine(
            TEST_DATABASE_URL,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    else:
        # PostgreSQL test database
        engine = create_engine(TEST_DATABASE_URL)

    # Create all tables
    Base.metadata.create_all(bind=engine)

    yield engine

    # Cleanup: drop all tables
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture(scope="function")
def db_session(db_engine):
    """
    Create a new database session for each test.
    Automatically rolls back changes after the test.
    Scope: function (new session per test)
    """
    connection = db_engine.connect()
    transaction = connection.begin()

    # Create session bound to this connection
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=connection)
    session = TestSessionLocal()

    yield session

    # Cleanup: rollback transaction and close connection
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture(autouse=True)
def _fresh_sign_in_throttle():
    """Every test starts with no attempts counted: the sign-in throttle keeps its counts in memory (PLAN step 2.5)."""
    from app.auth.throttle import reset_throttle

    reset_throttle()
    yield
    reset_throttle()


@pytest.fixture(autouse=True)
def _fresh_order_steps():
    """Every test starts with no order steps kept: a rolled-back test can leave the audit trail's highest id where the
    next test's records will put it, and the steps' cache would then answer with the last test's (DEC-185)."""
    from app.services import order_handoffs, possible_reasons

    order_handoffs._cache.clear()
    possible_reasons._cache.clear()  # the same for the groups behind possible reasons (DEC-205)
    yield
    order_handoffs._cache.clear()
    possible_reasons._cache.clear()


@pytest.fixture(scope="function")
def client(db_session):
    """
    Create FastAPI test client with dependency overrides.
    Uses the test database session instead of production DB.
    Scope: function (new client per test)
    """
    def override_get_db():
        try:
            yield db_session
        finally:
            pass  # Session cleanup handled by db_session fixture

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    # Cleanup: remove override
    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def admin_user(client, db_session):
    """
    Create admin user in test database.
    Returns the user object (not the token).
    Scope: function
    """
    # Call seed endpoint to create admin user
    response = client.post("/auth/seed")
    assert response.status_code in (201, 409), f"Failed to seed admin: {response.text}"

    # 409 means bootstrap user already exists; auth fixture can still login.
    if response.status_code == 409:
        return {"username": "admin"}

    user_data = response.json()
    return user_data


@pytest.fixture(scope="function")
def admin_token(client, admin_user):
    """
    Get JWT token for admin user.
    Scope: function
    """
    response = client.post(
        "/auth/login",
        data={"username": "admin", "password": "ovulite2026"},
        headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    assert response.status_code == 200, f"Failed to login admin: {response.text}"

    token_data = response.json()
    return token_data["access_token"]


@pytest.fixture(scope="function")
def auth_headers(admin_token):
    """
    Return authorization headers with Bearer token.
    Scope: function
    """
    return {"Authorization": f"Bearer {admin_token}"}


# Sample data fixtures for testing

@pytest.fixture
def sample_donor_data():
    """Sample donor data for testing"""
    return {
        "tag_id": "TEST-DONOR-001",
        "breed": "Holstein",
        "birth_weight_epd": 2.5,
        "notes": "Test donor for automated tests"
    }


@pytest.fixture
def sample_sire_data():
    """Sample sire data for testing"""
    return {
        "name": "TEST-SIRE-001",
        "breed": "Angus",
        "birth_weight_epd": 3.0,
        "semen_type": "Conventional",
        "notes": "Test sire for automated tests"
    }


@pytest.fixture
def sample_recipient_data():
    """Sample recipient data for testing"""
    return {
        "tag_id": "TEST-RECIP-001",
        "farm_location": "Test Farm",
        "cow_or_heifer": "Cow",
        "notes": "Test recipient for automated tests"
    }


@pytest.fixture
def sample_transfer_data():
    """Sample ET transfer data for testing (minimal required fields)"""
    return {
        "et_date": "2026-03-01",
        "recipient_tag": "TEST-RECIP-001",
        "donor_tag": "TEST-DONOR-001",
        "sire_name": "TEST-SIRE-001",
        "embryo_stage": 7,  # Blastocyst
        "embryo_grade": 1,
        "cl_measure_mm": 25.0,
        "protocol_name": "CIDR",
        "fresh_or_frozen": "Fresh",
        "technician_name": "Test Technician"
    }


@pytest.fixture
def sample_prediction_input():
    """Sample prediction input for testing"""
    return {
        "cl_measure_mm": 25.0,
        "embryo_stage": 7,
        "embryo_grade": 1,
        "protocol_name": "CIDR",
        "donor_breed": "Holstein",
        "fresh_or_frozen": "Fresh"
    }


@pytest.fixture(scope="function")
def admin_org_id(client, auth_headers) -> int:
    """Organization of the seeded admin.

    Prediction rows are org-scoped and organization_id is NOT NULL, so any test
    building one directly needs this. Read from /auth/me rather than hardcoded,
    so the tests survive a change to how seeding assigns organizations.
    """
    response = client.get("/auth/me", headers=auth_headers)
    assert response.status_code == 200, response.text
    return response.json()["organization_id"]


@pytest.fixture(scope="function")
def analytics_records(db_session, admin_org_id):
    """24 synthetic transfers in the admin's organization: two protocols, two donors, mixed outcomes.

    /analytics/* is computed from the caller's organization's own records, so an empty test database has nothing to
    show. (It used to serve the same CSV export to everyone, which is why these tests once passed with no data.)
    """
    from datetime import date, timedelta

    from app.models import Donor, Embryo, ETTransfer, Protocol
    from app.services import analytics_data

    analytics_data._cache.clear()
    protocols = [Protocol(organization_id=admin_org_id, name=name) for name in ("Synthetic CIDR", "Synthetic Ovsynch")]
    donors = [Donor(organization_id=admin_org_id, tag_id=f"SYN-DONOR-{i}", breed=breed)
              for i, breed in enumerate(("Synthetic Brahman", "Synthetic Holstein"))]
    db_session.add_all(protocols + donors)
    db_session.flush()
    results = ["Pregnant", "Open", "Open", None]
    for i in range(24):
        embryo = Embryo(organization_id=admin_org_id, donor_id=donors[i % 2].donor_id,
                        fresh_or_frozen="Fresh" if i % 3 else "Frozen")
        db_session.add(embryo)
        db_session.flush()
        db_session.add(ETTransfer(organization_id=admin_org_id, embryo_id=embryo.embryo_id,
                                  protocol_id=protocols[i % 2].protocol_id, et_date=date(2026, 1, 5) + timedelta(days=4 * i),
                                  pc1_result=results[i % 4], cl_measure_mm=12 + i % 12, heat_day=i % 3))
    db_session.flush()
    yield
    analytics_data._cache.clear()
