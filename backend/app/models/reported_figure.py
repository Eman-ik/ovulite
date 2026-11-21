"""A figure as a client report or a summary sheet wrote it (SRS FR2.50; Phase 4b, migration 046).

A client report's line about a transfer is a view of that transfer, not a second transfer: it is kept with the client
and, where one matches, the transfer it describes, and never added to a count of transfers, pregnancies or calvings.
Written by the importer (`app/services/dataset_import.py`); read on the transfer's page and the client's page.
"""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin

SOURCES = ("client_report", "summary_sheet")


class ReportedFigure(OrganizationScopedMixin, Base):
    __tablename__ = "reported_figures"

    reported_figure_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    source_key: Mapped[str] = mapped_column(String(60), nullable=False)
    report: Mapped[Optional[str]] = mapped_column(String(300))
    report_date: Mapped[Optional[date]] = mapped_column(Date)
    client_id: Mapped[Optional[int]] = mapped_column(ForeignKey("clients.client_id"), index=True)
    transfer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("et_transfers.transfer_id"), index=True)
    label: Mapped[Optional[str]] = mapped_column(String(300))
    value_as_written: Mapped[Optional[str]] = mapped_column(Text)
    fields: Mapped[Optional[dict]] = mapped_column(JSON)
    matches_record: Mapped[Optional[bool]] = mapped_column(Boolean)
    differences: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("organization_id", "source_key", name="uq_reported_figures_source_key"),
        CheckConstraint("source IN ('client_report', 'summary_sheet')", name="ck_reported_figures_source"),
    )
