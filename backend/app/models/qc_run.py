"""A quality-control run (SRS FR8.2, FR8.7, FR8.14, DR-17; migration 053, DEC-144).

Quality control reads the records on every request; a run is an administrator's, confirmed, and kept: its key (the same
records under the same settings have the same key), who and when, every threshold and model setting it used, what it read
and every alert it raised. Nothing edits or removes a run.
"""
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin


class QCRun(OrganizationScopedMixin, Base):
    __tablename__ = "qc_runs"
    __table_args__ = (
        CheckConstraint("status IN ('complete', 'stopped')", name="ck_qc_runs_status"),
        CheckConstraint("CASE WHEN status = 'stopped' THEN reason IS NOT NULL ELSE TRUE END", name="ck_qc_runs_reason"),
    )

    qc_run_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_key: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    run_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), nullable=False)
    records: Mapped[int] = mapped_column(Integer, nullable=False)
    observations: Mapped[int] = mapped_column(Integer, nullable=False)
    settings: Mapped[Any] = mapped_column(JSON, nullable=False)
    software_version: Mapped[str] = mapped_column(String(20), nullable=False)
    alerts: Mapped[Any] = mapped_column(JSON, nullable=False)
    new_alerts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
