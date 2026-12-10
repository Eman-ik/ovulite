"""The controlled lists forms choose from (SRS FR2.12; Phase 4a, migration 045): culture media (the IVM medium and the
IVF culture and fertilization media), semen suppliers (a sire's) and, since migration 061, breeds (an order's). Technicians, protocols, sites and farms, and
storage places have tables of their own. A new or changed value must be on its list; values recorded before the list
existed were copied into it by the migration, so nothing recorded is refused."""
from datetime import datetime

from typing import Optional

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin

LIST_NAMES = ("culture_medium", "semen_supplier", "breed")


class ControlledListItem(OrganizationScopedMixin, Base):
    __tablename__ = "controlled_list_items"

    item_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    list_name: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Merged media lots: this entry's history is counted with that one's (FR8.16, migration 053).
    merged_into_id: Mapped[Optional[int]] = mapped_column(ForeignKey("controlled_list_items.item_id", ondelete="RESTRICT"))
    merged_reason: Mapped[Optional[str]] = mapped_column(String(300))
    # A breed added on an order's form (the client brought it; migration 061): that order.
    added_for_order_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("client_orders.order_id", name="fk_controlled_list_items_order", ondelete="SET NULL"))

    __table_args__ = (
        CheckConstraint("list_name IN ('culture_medium', 'semen_supplier', 'breed')", name="ck_controlled_list_name"),
        CheckConstraint("merged_into_id IS NULL OR (merged_into_id <> item_id AND merged_reason IS NOT NULL)",
                        name="ck_controlled_list_merged"),
    )


Index("uq_controlled_list_item", ControlledListItem.organization_id, ControlledListItem.list_name,
      func.lower(ControlledListItem.name), unique=True)
