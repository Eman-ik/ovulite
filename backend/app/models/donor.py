from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Date, ForeignKey, Index, Integer, CheckConstraint, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import (AnimalStatusMixin, DeactivatableMixin, OrganizationScopedMixin, VersionedMixin,
                               animal_status_checks)

if TYPE_CHECKING:
    from app.models.embryo import Embryo
    from app.models.laboratory import Laboratory
    from app.models.opu_session import OPUSession


class Donor(OrganizationScopedMixin, DeactivatableMixin, AnimalStatusMixin, VersionedMixin, Base):
    __tablename__ = "donors"

    donor_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tag_id: Mapped[str] = mapped_column(String(50), nullable=False)
    # SRS FR2.1 (migration 045): the donor's farm, where known; with the tag it names the animal.
    farm_location: Mapped[Optional[str]] = mapped_column(String(200))
    # SRS FR2.33 (migration 046): the farm, from the farms register; `farm_location` stays the text as written.
    farm_id: Mapped[Optional[int]] = mapped_column(ForeignKey("laboratories.laboratory_id"), index=True)
    farm: Mapped[Optional["Laboratory"]] = relationship(foreign_keys=[farm_id])
    breed: Mapped[Optional[str]] = mapped_column(String(100))
    birth_weight_epd: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2))
    # Date of birth rather than an age column, for the same reason as
    # Recipient: a stored age is wrong the day after it is written.
    birth_date: Mapped[Optional[date]] = mapped_column(Date)
    parity: Mapped[Optional[int]] = mapped_column(Integer)
    reproductive_status: Mapped[Optional[str]] = mapped_column(String(30))
    reproductive_history: Mapped[Optional[str]] = mapped_column(Text)

    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    embryos: Mapped[list["Embryo"]] = relationship(back_populates="donor")
    opu_sessions: Mapped[list["OPUSession"]] = relationship(back_populates="donor")

    @property
    def age_years(self) -> float | None:
        """Age today, derived so it cannot go stale."""
        if self.birth_date is None:
            return None
        return round((date.today() - self.birth_date).days / 365.25, 1)

    __table_args__ = (
        # A tag is unique per organization and farm (SRS FR2.1, migration 045): laboratory reports reuse tags across
        # farms (600 is at two), so the farm keeps the animals apart, not text added to the tag. See the index below.
        *animal_status_checks("donors"),
    )


# One donor per tag and farm in an organization; a donor with no farm recorded is unique by its tag alone.
Index("uq_donors_org_tag_farm", Donor.organization_id, Donor.tag_id, func.coalesce(Donor.farm_location, ""),
      unique=True)
