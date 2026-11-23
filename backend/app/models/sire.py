from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import (AnimalStatusMixin, DeactivatableMixin, OrganizationScopedMixin, VersionedMixin,
                               animal_status_checks)

if TYPE_CHECKING:
    from app.models.embryo import Embryo


class Sire(OrganizationScopedMixin, DeactivatableMixin, AnimalStatusMixin, VersionedMixin, Base):
    __tablename__ = "sires"

    sire_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    breed: Mapped[Optional[str]] = mapped_column(String(100))
    birth_weight_epd: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2))
    semen_type: Mapped[Optional[str]] = mapped_column(String(50))
    # SRS FR2.12 (migration 045): chosen from the semen suppliers' controlled list.
    semen_supplier: Mapped[Optional[str]] = mapped_column(String(120))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    # SRS FR2.32 (migration 050): a semen source (stud or supplier, bull name, straw batch) or a full animal record.
    record_kind: Mapped[str] = mapped_column(String(20), nullable=False, default="Animal", server_default="Animal")
    straw_batch: Mapped[Optional[str]] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    embryos: Mapped[list["Embryo"]] = relationship(back_populates="sire")

    __table_args__ = (
        CheckConstraint(
            "semen_type IN ('Conventional', 'Sexed', 'Unknown')",
            name="ck_sires_semen_type",
        ),
        # name is unique per organization, not globally — two organizations
        # may each own a sire with the same name.
        UniqueConstraint("organization_id", "name", name="uq_sires_org_name"),
        CheckConstraint("record_kind IN ('Animal', 'Semen source')", name="ck_sires_record_kind"),
        CheckConstraint("CASE WHEN record_kind = 'Semen source' THEN semen_supplier IS NOT NULL ELSE TRUE END",
                        name="ck_sires_semen_source_supplier"),
        *animal_status_checks("sires"),
    )
