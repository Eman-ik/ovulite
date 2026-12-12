from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, Numeric, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import VoidableMixin, OrganizationScopedMixin, VersionedMixin

if TYPE_CHECKING:
    from app.models.embryo_ai_assessment import EmbryoAIAssessment
    from app.models.embryo_bank import StorageLocation
    from app.models.donor import Donor
    from app.models.embryo_image import EmbryoImage
    from app.models.embryo_observation import EmbryoObservation
    from app.models.et_transfer import ETTransfer
    from app.models.ivf_batch import IVFBatch
    from app.models.opu_session import OPUSession
    from app.models.sire import Sire


class Embryo(OrganizationScopedMixin, VoidableMixin, VersionedMixin, Base):
    __tablename__ = "embryos"

    embryo_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # EM-<year>-<nnnn>, given by the server (app/services/embryo_codes.py, migration 070, DEC-188); never a request's.
    code: Mapped[Optional[str]] = mapped_column(String(20))
    donor_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("donors.donor_id")
    )
    sire_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("sires.sire_id")
    )
    opu_id: Mapped[Optional[int]] = mapped_column(ForeignKey("opu_sessions.opu_id"))
    ivf_batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ivf_batches.ivf_batch_id"))
    # SRS FR3.5, BR3.5 (migration 047): IVF (made here, from its IVF batch), MOET or Brought in (from elsewhere, with
    # no batch); empty for the imported embryos with no batch, whose origin was not recorded.
    origin: Mapped[Optional[str]] = mapped_column(String(20))
    origin_note: Mapped[Optional[str]] = mapped_column(Text)
    opu_date: Mapped[Optional[date]] = mapped_column(Date)
    stage: Mapped[Optional[int]] = mapped_column(Integer)
    grade: Mapped[Optional[int]] = mapped_column(Integer)
    fresh_or_frozen: Mapped[Optional[str]] = mapped_column(String(20))
    cane_number: Mapped[Optional[str]] = mapped_column(String(50))
    freezing_date: Mapped[Optional[date]] = mapped_column(Date)
    ai_grade: Mapped[Optional[int]] = mapped_column(Integer)
    ai_viability: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    # Where the embryo is in its life, as distinct from what it looks like.
    # "In Culture" -> "Transferable"/"Discarded" -> "Frozen"/"Assigned" ->
    # "Transferred". Null means the lifecycle was never recorded, which is
    # true of anything imported before this column existed.
    status: Mapped[Optional[str]] = mapped_column(String(20))
    discarded_reason: Mapped[Optional[str]] = mapped_column(Text)

    # The frozen embryo bank (migration 029, FR3.16 to FR3.18): how it was frozen, where it is now, whose it is.
    freezing_method: Mapped[Optional[str]] = mapped_column(String(30))
    frozen_by_technician_id: Mapped[Optional[int]] = mapped_column(ForeignKey("technicians.technician_id"))
    straw_label: Mapped[Optional[str]] = mapped_column(String(60))
    # Set only by a placement or move (app/services/embryo_bank.py), cleared by its thaw; one embryo per straw.
    storage_location_id: Mapped[Optional[int]] = mapped_column(ForeignKey("storage_locations.location_id"))
    # The client who owns it; none means the programme. A client-owned embryo names its order line (FR2.55).
    owner_client_id: Mapped[Optional[int]] = mapped_column(ForeignKey("clients.client_id"))
    order_line_id: Mapped[Optional[int]] = mapped_column(ForeignKey("client_order_lines.line_id"))
    storage_end_date: Mapped[Optional[date]] = mapped_column(Date)

    notes: Mapped[Optional[str]] = mapped_column(Text)
    # SRS FR3.15 (migration 050): released to a client or sold: when, and where it went.
    released_on: Mapped[Optional[date]] = mapped_column(Date)
    released_to: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    donor: Mapped[Optional["Donor"]] = relationship(back_populates="embryos")
    sire: Mapped[Optional["Sire"]] = relationship(back_populates="embryos")
    opu_session: Mapped[Optional["OPUSession"]] = relationship(back_populates="embryos")
    ivf_batch: Mapped[Optional["IVFBatch"]] = relationship(back_populates="embryos")
    # AI output, deliberately separate from `grade` above, which is the
    # embryologist's. Nothing here writes that column.
    ai_assessments: Mapped[list["EmbryoAIAssessment"]] = relationship(
        back_populates="embryo", order_by="EmbryoAIAssessment.assessed_at.desc()"
    )

    images: Mapped[list["EmbryoImage"]] = relationship(back_populates="embryo")
    observations: Mapped[list["EmbryoObservation"]] = relationship(
        back_populates="embryo",
        cascade="all, delete-orphan",
        order_by="EmbryoObservation.day_number",
    )
    transfers: Mapped[list["ETTransfer"]] = relationship(back_populates="embryo")
    storage_location: Mapped[Optional["StorageLocation"]] = relationship(foreign_keys=[storage_location_id])

    @property
    def storage_location_label(self) -> Optional[str]:
        """Where the embryo is in the bank now, e.g. "Tank 1 · Canister 3 · Cane 12 · Straw 2"; None when not in it."""
        return self.storage_location.label if self.storage_location else None

    __table_args__ = (
        CheckConstraint("stage BETWEEN 1 AND 9", name="ck_embryos_stage"),
        CheckConstraint("grade BETWEEN 1 AND 3", name="ck_embryos_grade"),
        CheckConstraint(
            "fresh_or_frozen IN ('Fresh', 'Frozen')",
            name="ck_embryos_fresh_or_frozen",
        ),
        CheckConstraint(
            "status IS NULL OR status IN "
            "('In Culture', 'Transferable', 'Frozen', 'Thawed', 'Assigned', 'Transferred', 'Discarded', 'Released')",
            name="ck_embryos_status",
        ),
        CheckConstraint("origin IS NULL OR origin IN ('IVF', 'MOET', 'Brought in')", name="ck_embryos_origin"),
        CheckConstraint("CASE WHEN status = 'Released' THEN released_on IS NOT NULL AND released_to IS NOT NULL "
                        "ELSE TRUE END", name="ck_embryos_released"),
        CheckConstraint("CASE WHEN origin = 'IVF' THEN ivf_batch_id IS NOT NULL "
                        "WHEN origin IN ('MOET', 'Brought in') THEN ivf_batch_id IS NULL ELSE true END",
                        name="ck_embryos_origin_batch"),
        CheckConstraint(
            "freezing_method IS NULL OR freezing_method IN "
            "('Slow freezing', 'Vitrification', 'Direct transfer', 'Other')",
            name="ck_embryos_freezing_method",
        ),
        # Two embryos cannot occupy the same straw position (FR3.16); a voided embryo holds none.
        Index("uq_embryos_storage_location", "storage_location_id", unique=True,
              postgresql_where=text("storage_location_id IS NOT NULL AND voided_at IS NULL"),
              sqlite_where=text("storage_location_id IS NOT NULL AND voided_at IS NULL")),
        Index("uq_embryos_org_code", "organization_id", "code", unique=True,
              postgresql_where=text("code IS NOT NULL"), sqlite_where=text("code IS NOT NULL")),
    )
