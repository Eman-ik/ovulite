"""The donors of an OPU session, in the order recorded (schema proposal change 1, migration 021, DEC-94).

A pooled session (the lab collected two cows' oocytes together, written e.g. ``612+2/4``) has several donors. Its totals
stay on the session and are never split between them, because nothing records how they split. A donor's figures count
every session the donor was part of, and say which were pooled (the owner's rule, DEC-94; SRS FR3.9, OI-6).

``opu_sessions.donor_id`` is kept and means "the donor, when there is exactly one", so single-donor code keeps working.
The listener below keeps the two in step: a session saved with a ``donor_id`` and no donor rows gets its row, and a
change to a single-donor session's ``donor_id`` moves its row.
"""
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, SmallInteger, String, Text, UniqueConstraint, event, inspect
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from app.database import Base
from app.models.mixins import OrganizationScopedMixin

if TYPE_CHECKING:
    from app.models.client_order import ClientOrderLine
    from app.models.donor import Donor
    from app.models.opu_session import OPUSession


class OPUSessionDonor(OrganizationScopedMixin, Base):
    __tablename__ = "opu_session_donors"
    __table_args__ = (
        UniqueConstraint("opu_id", "position", name="uq_opu_session_donors_position"),
        CheckConstraint("position >= 1", name="ck_opu_session_donors_position"),
        Index("ix_opu_session_donors_org_donor", "organization_id", "donor_id"),
        Index("ix_opu_session_donors_order_line", "order_line_id"),  # migration 073
    )

    opu_id: Mapped[int] = mapped_column(ForeignKey("opu_sessions.opu_id", ondelete="CASCADE"), primary_key=True)
    donor_id: Mapped[int] = mapped_column(ForeignKey("donors.donor_id"), primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # The register's text for this donor, kept as written.
    donor_tag_as_recorded: Mapped[Optional[str]] = mapped_column(String(100))
    # Only when recorded per donor; a pooled session usually records one total, which stays on the session.
    oocytes_recovered: Mapped[Optional[int]] = mapped_column(Integer)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    # DEC-206 (migration 073): the order line this donor serves when it is not the session's own: two clients' cows
    # collected together serve both orders. Empty: the session's line.
    order_line_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("client_order_lines.line_id", name="fk_opu_session_donors_order_line"))

    session: Mapped["OPUSession"] = relationship(back_populates="donor_links")
    donor: Mapped["Donor"] = relationship()
    order_line: Mapped[Optional["ClientOrderLine"]] = relationship()


@event.listens_for(Session, "before_flush")
def _keep_single_donor_rows(session, _flush_context, _instances):
    from app.models.opu_session import OPUSession

    for instance in list(session.new) + list(session.dirty):
        if not isinstance(instance, OPUSession) or instance.donor_id is None:
            continue
        links = instance.donor_links
        if not links:
            instance.donor_links.append(OPUSessionDonor(
                donor_id=instance.donor_id, position=1, organization_id=instance.organization_id))
        elif len(links) == 1 and links[0].donor_id != instance.donor_id \
                and inspect(instance).attrs.donor_id.history.has_changes():
            links[0].donor_id = instance.donor_id
