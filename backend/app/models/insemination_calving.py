"""An insemination's calving or loss (SRS FR4.32; Phase 4d, migration 047).

The same rules as a transfer's (`calving_records`, FR4.8, FR4.9): one per cycle; dated, or recorded as written with no
date (`date_basis` not_recorded, set by the server), never estimated; not before the insemination, not in the future.
Kept apart from `calving_records`, which every transfer analysis reads: an insemination is never counted in a transfer
rate (DEC-96).
"""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin

OUTCOMES = ("Live Birth", "Stillbirth", "Abortion")


class InseminationCalving(OrganizationScopedMixin, Base):
    __tablename__ = "insemination_calvings"
    __table_args__ = (
        UniqueConstraint("cycle_id", name="uq_insemination_calvings_cycle"),
        CheckConstraint("outcome IN ('Live Birth', 'Stillbirth', 'Abortion')", name="ck_insemination_calvings_outcome"),
        CheckConstraint("calf_sex IS NULL OR calf_sex IN ('Male', 'Female', 'Unknown')",
                        name="ck_insemination_calvings_calf_sex"),
        CheckConstraint("date_basis IN ('recorded', 'not_recorded')", name="ck_insemination_calvings_date_basis"),
        CheckConstraint("CASE WHEN date_basis = 'recorded' THEN calving_date IS NOT NULL "
                        "ELSE calving_date IS NULL AND recorded_as IS NOT NULL END",
                        name="ck_insemination_calvings_date"),
    )

    calving_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cycle_id: Mapped[int] = mapped_column(ForeignKey("insemination_cycles.cycle_id", ondelete="CASCADE"), nullable=False)
    calving_date: Mapped[Optional[date]] = mapped_column(Date)
    date_basis: Mapped[str] = mapped_column(String(20), nullable=False, default="recorded", server_default="recorded")
    recorded_as: Mapped[Optional[str]] = mapped_column(String(200))
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)
    calf_sex: Mapped[Optional[str]] = mapped_column(String(10))
    gestation_days: Mapped[Optional[int]] = mapped_column(Integer)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    recorded_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
