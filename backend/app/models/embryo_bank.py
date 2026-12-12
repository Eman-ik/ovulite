"""The frozen embryo bank (SRS FR3.16 to FR3.20, FR3.23; migration 029, PLAN step 3.2, DEC-101).

``storage_locations`` is the controlled list of straw positions: tank, canister, cane (or goblet) and position. A
frozen embryo's current place is ``embryos.storage_location_id``; no two embryos share one (a partial unique index).
``embryo_moves`` records every placement, the first one included, with the date and the person. ``embryo_thaws``
records an embryo's one thaw: when, who, whether it survived, and the transfer it was for. A thaw takes the embryo out
of the bank: it becomes Thawed, or Discarded with the reason "failed thaw". ``app/services/embryo_bank.py`` keeps the
rules.
"""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import (JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, SmallInteger, String,
                        Text, UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import DeactivatableMixin, OrganizationScopedMixin, VersionedMixin



def tank_name(tank: str) -> str:
    """A tank as people say it: "Tank 1" for a tank called 1, and "Tank 1", not "Tank Tank 1", for one called Tank 1."""
    return tank if tank.strip().lower().startswith("tank") else f"Tank {tank}"

class StorageLocation(OrganizationScopedMixin, DeactivatableMixin, VersionedMixin, Base):
    """One straw position in the bank. A position that is no longer used is deactivated, never deleted."""

    __tablename__ = "storage_locations"

    location_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tank: Mapped[str] = mapped_column(String(40), nullable=False)
    canister: Mapped[str] = mapped_column(String(40), nullable=False)
    cane: Mapped[str] = mapped_column(String(40), nullable=False)  # or goblet
    position: Mapped[str] = mapped_column(String(20), nullable=False)  # the straw's position on the cane
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("organization_id", "tank", "canister", "cane", "position", name="uq_storage_locations_place"),
    )

    @property
    def label(self) -> str:
        return f"{tank_name(self.tank)} · Canister {self.canister} · Cane {self.cane} · Straw {self.position}"


class EmbryoMove(OrganizationScopedMixin, Base):
    """An embryo placed in the bank or moved within it (FR3.19). From nowhere is its first placement."""

    __tablename__ = "embryo_moves"

    move_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    embryo_id: Mapped[int] = mapped_column(ForeignKey("embryos.embryo_id"), nullable=False, index=True)
    from_location_id: Mapped[Optional[int]] = mapped_column(ForeignKey("storage_locations.location_id"))
    to_location_id: Mapped[int] = mapped_column(ForeignKey("storage_locations.location_id"), nullable=False)
    moved_on: Mapped[date] = mapped_column(Date, nullable=False)
    technician_id: Mapped[Optional[int]] = mapped_column(ForeignKey("technicians.technician_id"))
    recorded_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    from_location: Mapped[Optional[StorageLocation]] = relationship(foreign_keys=[from_location_id])
    to_location: Mapped[StorageLocation] = relationship(foreign_keys=[to_location_id])


class EmbryoThaw(OrganizationScopedMixin, Base):
    """An embryo's thaw (FR3.20): one per embryo, since a thawed embryo is never frozen again (§3.12.3)."""

    __tablename__ = "embryo_thaws"

    thaw_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    embryo_id: Mapped[int] = mapped_column(ForeignKey("embryos.embryo_id"), nullable=False, unique=True)
    thawed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    technician_id: Mapped[Optional[int]] = mapped_column(ForeignKey("technicians.technician_id"))
    survived: Mapped[bool] = mapped_column(Boolean, nullable=False)
    stage: Mapped[Optional[int]] = mapped_column(SmallInteger)  # after thawing, if assessed
    grade: Mapped[Optional[int]] = mapped_column(SmallInteger)
    from_location_id: Mapped[Optional[int]] = mapped_column(ForeignKey("storage_locations.location_id"))
    transfer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("et_transfers.transfer_id"), index=True)
    recorded_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    from_location: Mapped[Optional[StorageLocation]] = relationship(foreign_keys=[from_location_id])

    __table_args__ = (
        CheckConstraint("stage IS NULL OR stage BETWEEN 1 AND 9", name="ck_embryo_thaws_stage"),
        CheckConstraint("grade IS NULL OR grade BETWEEN 1 AND 3", name="ck_embryo_thaws_grade"),
    )


class BankStockCount(OrganizationScopedMixin, Base):
    """SRS FR3.22 (migration 050): straws counted in a tank, or one canister of it, against the records then."""

    __tablename__ = "bank_stock_counts"

    count_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tank: Mapped[str] = mapped_column(String(40), nullable=False)
    canister: Mapped[Optional[str]] = mapped_column(String(40))
    counted_on: Mapped[date] = mapped_column(Date, nullable=False)
    straws_counted: Mapped[int] = mapped_column(Integer, nullable=False)
    straws_recorded: Mapped[int] = mapped_column(Integer, nullable=False)  # the records' number when counted
    recorded_embryo_ids: Mapped[list] = mapped_column(JSON, nullable=False)
    counted_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        CheckConstraint("straws_counted >= 0 AND straws_recorded >= 0", name="ck_bank_stock_counts_numbers"),
    )
