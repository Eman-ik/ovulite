"""An order's handovers (migration 063, DEC-175).

The programme commits to a pregnancy confirmed at the second check (the order's ``delivered_basis``, "Confirmed
(PC2)" on screen). A handover is the administrator's record that one such pregnancy was handed to the client: a
transfer or an insemination of the order, the day, and who recorded it. Voided with a reason, never deleted; a
pregnancy is handed over once among the records not voided.
"""
from datetime import date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import OrganizationScopedMixin, VoidableMixin

if TYPE_CHECKING:
    from app.models.user import User


class OrderDelivery(OrganizationScopedMixin, VoidableMixin, Base):
    __tablename__ = "order_deliveries"

    delivery_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("client_orders.order_id"), nullable=False, index=True)
    transfer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("et_transfers.transfer_id"))
    cycle_id: Mapped[Optional[int]] = mapped_column(ForeignKey("insemination_cycles.cycle_id"))
    delivered_on: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text)
    recorded_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    recorded_by: Mapped[Optional["User"]] = relationship(foreign_keys=[recorded_by_id])

    __table_args__ = (
        CheckConstraint("(transfer_id IS NULL) <> (cycle_id IS NULL)", name="ck_order_deliveries_one_record"),
        Index("uq_order_deliveries_transfer", "transfer_id", unique=True,
              postgresql_where=text("transfer_id IS NOT NULL AND voided_at IS NULL"),
              sqlite_where=text("transfer_id IS NOT NULL AND voided_at IS NULL")),
        Index("uq_order_deliveries_cycle", "cycle_id", unique=True,
              postgresql_where=text("cycle_id IS NOT NULL AND voided_at IS NULL"),
              sqlite_where=text("cycle_id IS NOT NULL AND voided_at IS NULL")),
    )
