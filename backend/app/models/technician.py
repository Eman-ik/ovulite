from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import OrganizationScopedMixin, VersionedMixin

if TYPE_CHECKING:
    from app.models.et_transfer import ETTransfer


class Technician(OrganizationScopedMixin, VersionedMixin, Base):
    __tablename__ = "technicians"

    technician_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[Optional[str]] = mapped_column(
        String(50), server_default="ET Technician"
    )
    active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # The same person recorded under another name: their work is counted with that record (FR8.16, migration 053).
    same_person_as_id: Mapped[Optional[int]] = mapped_column(ForeignKey("technicians.technician_id", ondelete="RESTRICT"))
    same_person_reason: Mapped[Optional[str]] = mapped_column(String(300))

    # Relationships
    transfers: Mapped[list["ETTransfer"]] = relationship(back_populates="technician")

    __table_args__ = (
        # name is unique per organization, not globally — two organizations
        # may each employ a technician with the same name.
        UniqueConstraint("organization_id", "name", name="uq_technicians_org_name"),
        CheckConstraint("same_person_as_id IS NULL OR (same_person_as_id <> technician_id AND "
                        "same_person_reason IS NOT NULL)", name="ck_technicians_same_person"),
    )
