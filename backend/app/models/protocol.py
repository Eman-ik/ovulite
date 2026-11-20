from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import DeactivatableMixin, OrganizationScopedMixin, VersionedMixin

if TYPE_CHECKING:
    from app.models.et_transfer import ETTransfer
    from app.models.protocol_log import ProtocolLog
    from app.models.protocol_step import ProtocolStep
    from app.models.synchronization_enrollment import SynchronizationEnrollment


class Protocol(OrganizationScopedMixin, DeactivatableMixin, VersionedMixin, Base):
    __tablename__ = "protocols"

    protocol_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    # SRS FR4.10, FR4.27 (migration 039): "Natural heat" is a protocol with no hormone steps; a transfer on it
    # records the observed estrus date. Insemination cycles use the same templates (FR4.33).
    protocol_type: Mapped[str] = mapped_column(String(20), nullable=False, default="Synchronization",
                                               server_default="Synchronization")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # Relationships
    transfers: Mapped[list["ETTransfer"]] = relationship(back_populates="protocol")
    protocol_logs: Mapped[list["ProtocolLog"]] = relationship(
        back_populates="protocol"
    )
    steps: Mapped[list["ProtocolStep"]] = relationship(
        back_populates="protocol",
        cascade="all, delete-orphan",
        order_by="ProtocolStep.day_offset",
    )
    enrollments: Mapped[list["SynchronizationEnrollment"]] = relationship(
        back_populates="protocol"
    )

    __table_args__ = (
        # name is unique per organization, not globally — two organizations
        # may each define their own protocol with the same name.
        UniqueConstraint("organization_id", "name", name="uq_protocols_org_name"),
        CheckConstraint("protocol_type IN ('Synchronization', 'Natural heat')", name="ck_protocols_type"),
    )
