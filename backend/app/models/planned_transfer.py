"""A planned transfer: an embryo reserved for a recipient on a date (SRS FR4.19, §3.12.6; migration 035, DEC-107 step 11).

It ends Done, when the transfer is saved, or Cancelled, with the reason and the embryo's fate: returned to stock
(frozen and never thawed, or fresh and still usable) or discarded (thawed, or fresh and no longer usable). An embryo,
and a recipient, has at most one open plan. The rules are in ``app/services/field_rules.py``.
"""
from datetime import date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import OrganizationScopedMixin, VersionedMixin

if TYPE_CHECKING:
    from app.models.embryo import Embryo
    from app.models.recipient import Recipient

PLAN_STATES = ("Planned", "Done", "Cancelled")
EMBRYO_FATES = ("Returned to stock", "Discarded")


class PlannedTransfer(OrganizationScopedMixin, VersionedMixin, Base):
    __tablename__ = "planned_transfers"
    __table_args__ = (
        CheckConstraint("status IN ('Planned', 'Done', 'Cancelled')", name="ck_planned_transfers_status"),
        CheckConstraint("embryo_fate IS NULL OR embryo_fate IN ('Returned to stock', 'Discarded')",
                        name="ck_planned_transfers_fate"),
        CheckConstraint("CASE WHEN status = 'Cancelled' THEN cancel_reason IS NOT NULL AND embryo_fate IS NOT NULL "
                        "ELSE cancel_reason IS NULL AND embryo_fate IS NULL END", name="ck_planned_transfers_cancel"),
        CheckConstraint("CASE WHEN status = 'Done' THEN transfer_id IS NOT NULL ELSE transfer_id IS NULL END",
                        name="ck_planned_transfers_done"),
        Index("uq_planned_transfers_embryo_open", "embryo_id", unique=True,
              postgresql_where=text("status = 'Planned'"), sqlite_where=text("status = 'Planned'")),
        Index("uq_planned_transfers_recipient_open", "recipient_id", unique=True,
              postgresql_where=text("status = 'Planned'"), sqlite_where=text("status = 'Planned'")),
    )

    planned_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("recipients.recipient_id"), nullable=False, index=True)
    embryo_id: Mapped[int] = mapped_column(ForeignKey("embryos.embryo_id"), nullable=False, index=True)
    planned_date: Mapped[date] = mapped_column(Date, nullable=False)
    enrollment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("synchronization_enrollments.enrollment_id"))
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="Planned", server_default="Planned")
    cancel_reason: Mapped[Optional[str]] = mapped_column(Text)
    embryo_fate: Mapped[Optional[str]] = mapped_column(String(20))
    transfer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("et_transfers.transfer_id"))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    ended_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[Optional[datetime]] = mapped_column()

    recipient: Mapped["Recipient"] = relationship()
    embryo: Mapped["Embryo"] = relationship()
