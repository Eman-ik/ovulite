"""The terminal outcome of a transfer.

Kept separate from ``pregnancy_checks`` because calving is a different kind of
event: a check observes an ongoing state and may be repeated, whereas calving
happens once and ends the pregnancy. Folding both into one table would mean a
``result`` column whose allowed values depend on a type discriminator, and a
"latest check" query that has to know to exclude the terminal row.

This is the table that makes **live birth rate** computable. Until it has
rows, the reproductive funnel's final stage stays explicitly "not tracked"
rather than showing a fabricated zero.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import OrganizationScopedMixin, VersionedMixin

if TYPE_CHECKING:
    from app.models.et_transfer import ETTransfer

# Abortion and stillbirth are recorded distinctly: both end the pregnancy
# without a live calf, but they fail at different stages and have different
# causes, so collapsing them would hide which one a programme has.
CALVING_OUTCOMES = ("Live Birth", "Stillbirth", "Abortion")
CALF_SEXES = ("Male", "Female", "Unknown")


class CalvingRecord(OrganizationScopedMixin, VersionedMixin, Base):
    __tablename__ = "calving_records"

    calving_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    transfer_id: Mapped[int] = mapped_column(
        ForeignKey("et_transfers.transfer_id"), nullable=False, index=True
    )
    # Empty when the register gives no date (migration 022): date_basis says so, and recorded_as keeps its words.
    # No date is ever estimated from "Abort 152 days".
    calving_date: Mapped[Optional[date]] = mapped_column(Date)
    date_basis: Mapped[str] = mapped_column(String(20), nullable=False, default="recorded", server_default="recorded")
    recorded_as: Mapped[Optional[str]] = mapped_column(String(200))
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)

    calf_sex: Mapped[Optional[str]] = mapped_column(String(10))
    calf_weight_kg: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    gestation_days: Mapped[Optional[int]] = mapped_column()
    assisted: Mapped[Optional[bool]] = mapped_column()
    # SRS FR4.26 (migration 049): single (1) or twins (2), empty when not recorded; a second calf only with twins.
    calf_count: Mapped[Optional[int]] = mapped_column(SmallInteger)
    second_calf_sex: Mapped[Optional[str]] = mapped_column(String(10))
    second_calf_outcome: Mapped[Optional[str]] = mapped_column(String(20))
    second_calf_weight_kg: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    transfer: Mapped["ETTransfer"] = relationship(back_populates="calving_record")

    __table_args__ = (
        CheckConstraint(
            "outcome IN ('Live Birth', 'Stillbirth', 'Abortion')",
            name="ck_calving_records_outcome",
        ),
        CheckConstraint(
            "calf_sex IN ('Male', 'Female', 'Unknown')",
            name="ck_calving_records_calf_sex",
        ),
        # A transfer produces at most one calving event. Twins are recorded on
        # the single row (calf_count 2 and the second calf's columns, migration 049); a
        # second row would double-count the transfer in every rate that uses this table.
        UniqueConstraint("transfer_id", name="uq_calving_records_transfer"),
        CheckConstraint("date_basis IN ('recorded', 'not_recorded')", name="ck_calving_records_date_basis"),
        CheckConstraint("calf_count IN (1, 2)", name="ck_calving_records_calf_count"),
        CheckConstraint("second_calf_sex IN ('Male', 'Female', 'Unknown')", name="ck_calving_records_second_calf_sex"),
        CheckConstraint("second_calf_outcome IN ('Live Birth', 'Stillbirth')",
                        name="ck_calving_records_second_calf_outcome"),
        CheckConstraint("CASE WHEN calf_count = 2 THEN TRUE ELSE second_calf_sex IS NULL AND second_calf_outcome IS NULL "
                        "AND second_calf_weight_kg IS NULL END", name="ck_calving_records_second_calf_twins"),
        CheckConstraint("(calving_date IS NOT NULL) = (date_basis = 'recorded')",
                        name="ck_calving_records_date_matches_basis"),
    )
