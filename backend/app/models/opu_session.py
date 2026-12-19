from datetime import date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Date, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import VoidableMixin, OrganizationScopedMixin, VersionedMixin

if TYPE_CHECKING:
    from app.models.client_order import ClientOrderLine
    from app.models.laboratory import Laboratory
    from app.models.donor import Donor
    from app.models.embryo import Embryo
    from app.models.ivf_batch import IVFBatch
    from app.models.ivm_batch import IVMBatch
    from app.models.opu_session_donor import OPUSessionDonor
    from app.models.technician import Technician


class OPUSession(OrganizationScopedMixin, VoidableMixin, VersionedMixin, Base):
    """A single ovum-pickup event: one donor, or several when the lab pooled them (``donor_links``, migration 021).

    Backfilled rows (see migration 006) are grouped from historical embryo
    records by (donor_id, opu_date) — the only grouping the flat historical
    data actually supports. Follicle/oocyte counts are unknown for those and
    left null rather than fabricated.
    """

    __tablename__ = "opu_sessions"

    opu_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # The donor when there is exactly one; empty for a pooled session. The donors are in ``donor_links``.
    donor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("donors.donor_id"))
    opu_date: Mapped[date] = mapped_column(Date, nullable=False)
    technician_id: Mapped[Optional[int]] = mapped_column(ForeignKey("technicians.technician_id"))
    # Kept as the imported source record. New writes set laboratory_id;
    # see app/models/laboratory.py.
    farm_location: Mapped[Optional[str]] = mapped_column(String(200))
    # SRS FR2.33 (migration 046): the farm, from the farms register; `farm_location` stays the text as written.
    farm_id: Mapped[Optional[int]] = mapped_column(ForeignKey("laboratories.laboratory_id"), index=True)
    farm: Mapped[Optional["Laboratory"]] = relationship(foreign_keys=[farm_id])
    laboratory_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("laboratories.laboratory_id"), index=True
    )
    total_follicles: Mapped[Optional[int]] = mapped_column(Integer)
    oocytes_recovered: Mapped[Optional[int]] = mapped_column(Integer)
    viable_oocytes: Mapped[Optional[int]] = mapped_column(Integer)
    # Oocyte quality at recovery, as counts per grade rather than a row per
    # oocyte: COCs are graded in a dish and tallied, and 20 rows carrying only
    # a grade would add storage without adding information.
    grade_a_oocytes: Mapped[Optional[int]] = mapped_column(Integer)
    grade_b_oocytes: Mapped[Optional[int]] = mapped_column(Integer)
    grade_c_oocytes: Mapped[Optional[int]] = mapped_column(Integer)
    degenerated_oocytes: Mapped[Optional[int]] = mapped_column(Integer)
    oocyte_morphology_notes: Mapped[Optional[str]] = mapped_column(Text)

    notes: Mapped[Optional[str]] = mapped_column(Text)
    # The client order line this work serves (migration 061, optional; the imported records have none).
    order_line_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("client_order_lines.line_id", name="fk_opu_sessions_order_line"), index=True)
    order_line: Mapped[Optional["ClientOrderLine"]] = relationship(foreign_keys=[order_line_id])
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    laboratory: Mapped[Optional["Laboratory"]] = relationship(back_populates="opu_sessions",
                                                              foreign_keys="OPUSession.laboratory_id")
    donor: Mapped[Optional["Donor"]] = relationship(back_populates="opu_sessions")
    donor_links: Mapped[list["OPUSessionDonor"]] = relationship(
        back_populates="session", order_by="OPUSessionDonor.position", cascade="all, delete-orphan",
        passive_deletes=True,
    )
    technician: Mapped[Optional["Technician"]] = relationship()
    embryos: Mapped[list["Embryo"]] = relationship(back_populates="opu_session")
    ivf_batches: Mapped[list["IVFBatch"]] = relationship(back_populates="opu_session")
    ivm_batches: Mapped[list["IVMBatch"]] = relationship(
        back_populates="opu_session", cascade="all, delete-orphan"
    )

    @property
    def donor_ids(self) -> list[int]:
        """Every donor of the session, in the order recorded."""
        return [link.donor_id for link in self.donor_links]

    @property
    def pooled(self) -> bool:
        return len(self.donor_links) > 1

    @property
    def donor_label(self) -> Optional[str]:
        """The donor's tag, or for a pooled session every tag and the word "pooled": "612 + 2/4 (pooled)"."""
        if not self.pooled:
            return self.donor.tag_id if self.donor else None
        tags = [link.donor.tag_id if link.donor else str(link.donor_id) for link in self.donor_links]
        return " + ".join(tags) + " (pooled)"
