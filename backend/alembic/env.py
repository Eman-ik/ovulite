import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool, text

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))  
from app.database import Base
from app.models import (  # noqa: F401 — ensure all models registered
    Anomaly,
    Donor,
    Embryo,
    EmbryoImage,
    ETTransfer,
    IVFBatch,
    OPUSession,
    Prediction,
    Protocol,
    ProtocolLog,
    Recipient,
    Sire,
    Technician,
    User,
)

config = context.config

# Override sqlalchemy.url from environment
database_url = os.getenv(
    "DATABASE_URL",
    "postgresql://ovulite:ovulite_dev_password@db:5432/ovulite",
)
# Fallback to local SQLite if running outside Docker and DATABASE_URL points to 'db' host
if "@db" in database_url and not os.path.exists("/.dockerenv"):
    database_url = "sqlite:///./ovulite_local.db"

config.set_main_option("sqlalchemy.url", database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode — generates SQL script."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


# Alembic creates alembic_version.version_num as VARCHAR(32), but revision "002_organization_tenant_foundation" is
# 34 characters, so `alembic upgrade head` failed on every fresh PostgreSQL database. SQLite does not enforce the
# length, which is why the tests never saw it. This touches only Alembic's own bookkeeping table.
VERSION_NUM_LENGTH = 64


def _ensure_version_table_fits(connection) -> None:
    """On PostgreSQL, create alembic_version wide enough before Alembic does, or widen an existing narrow one."""
    if connection.dialect.name != "postgresql":
        return
    with connection.begin():
        connection.execute(text(
            f"CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR({VERSION_NUM_LENGTH}) NOT NULL, "
            "CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num))"))
        width = connection.execute(text(
            "SELECT character_maximum_length FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = 'alembic_version' "
            "AND column_name = 'version_num'")).scalar()
        if width is not None and width < VERSION_NUM_LENGTH:
            connection.execute(text(
                f"ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR({VERSION_NUM_LENGTH})"))


def run_migrations_online() -> None:
    """Run migrations in 'online' mode — connects to database."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        _ensure_version_table_fits(connection)
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
