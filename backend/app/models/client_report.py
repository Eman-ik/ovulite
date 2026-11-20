"""Every client report produced, kept as it was produced (SRS FR10.15; Phase 1 step 23, migration 040).

The report's own bytes are kept with their SHA-256, so the copy a client was sent can be produced again exactly, with
who produced it and when, the release that built it (`app/version.py`), its number among the client's reports, and,
once recorded, when it was sent, to whom and by whom. A report for an order belongs to the order's client.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin


class ClientReport(OrganizationScopedMixin, Base):
    __tablename__ = "client_reports"

    report_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.client_id"), nullable=False, index=True)
    order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("client_orders.order_id"))
    number: Mapped[int] = mapped_column(Integer, nullable=False)  # 1, 2, 3 ... among this client's reports
    format: Mapped[str] = mapped_column(String(4), nullable=False)
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    media_type: Mapped[str] = mapped_column(String(50), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    release: Mapped[str] = mapped_column(String(20), nullable=False)
    produced_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    produced_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    sent_to: Mapped[Optional[str]] = mapped_column(Text)
    sent_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))

    __table_args__ = (
        UniqueConstraint("client_id", "number", name="uq_client_reports_client_number"),
        CheckConstraint("format IN ('pdf', 'csv')", name="ck_client_reports_format"),
        CheckConstraint("(sent_at IS NULL) = (sent_to IS NULL)", name="ck_client_reports_sent"),
    )
