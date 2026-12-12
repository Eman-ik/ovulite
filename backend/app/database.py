import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# The database must be stated. Without an address, or with the Docker host named outside Docker, this used to switch to
# a local SQLite file: the backend started normally and showed an empty app, with nothing saying why (REL-11).
DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is not set. Refusing to start rather than guess which database to use; "
        "docs/RUNNING.md gives the development database's address."
    )

engine_args = {
    "pool_pre_ping": False,  # Disable ping - can cause hangs
    "connect_args": {}
}

if "sqlite" in DATABASE_URL:
    # SQLite doesn't support the pool arguments used for Postgres
    engine_args["connect_args"] = {"check_same_thread": False}
else:
    engine_args.update({
        "pool_size": int(os.getenv("DB_POOL_SIZE", "10")),
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "20")),
        "pool_recycle": int(os.getenv("DB_POOL_RECYCLE", "3600")),
    })

engine = create_engine(
    DATABASE_URL,
    echo=os.getenv("SQLALCHEMY_ECHO", "false").lower() == "true",
    # Keep bound values out of exception messages. A failed INSERT INTO users otherwise carried the password hash
    # into the error log (and, before the error handler stopped echoing exceptions, into the response).
    hide_parameters=True,
    **engine_args
)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI dependency — yields a database session and closes after use."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Registers the flush-time rule that a row may only reference rows of its own organization, for every session.
from app.services import tenancy  # noqa: E402,F401
from app.services import column_limits  # noqa: E402,F401  (what a column can hold, on every flush; DEC-151)
from app.services import farms  # noqa: E402,F401  (SRS FR2.33: the farms register on every flush)
from app.services import client_codes  # noqa: E402,F401  (every client has a code, owner 9 December 2026)
from app.services import order_codes  # noqa: E402,F401  (a new order is numbered CO-<year>-<nn>, DEC-172)
from app.services import embryo_codes  # noqa: E402,F401  (a new embryo is coded EM-<year>-<nnnn>, DEC-188)
from app.services import order_tracking  # noqa: E402,F401  (a new order is given its tracking ID, DEC-191)
