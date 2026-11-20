"""The configurable values as the application started with them (SRS MAINT-8; Phase 1 step 24, migration 041).

A record is kept when the values differ from the last one: the release, when, every value, and which changed
(before, after). Values are set by a release or a deployment setting, never on a screen
(`app/services/configuration.py`), so a change is recorded the first time the application runs with it.
"""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ConfigurationSnapshot(Base):
    __tablename__ = "configuration_snapshots"

    snapshot_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    release: Mapped[str] = mapped_column(String(20), nullable=False)
    config_values: Mapped[dict] = mapped_column(JSON, nullable=False)
    changed: Mapped[list] = mapped_column(JSON, nullable=False)
    first: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
