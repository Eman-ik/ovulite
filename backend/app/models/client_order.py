"""Client orders and their lines (migration 025, PLAN step 3.2, DEC-97; SRS FR2.53 to FR2.59).

An order is what a client asked for: so many pregnancies, on terms recorded as text. Its lines are the donor x sire
pairings or the single ordered pregnancies. Transfers and inseminations that serve a line link to it
(``order_line_id``), so each counts toward at most one line (FR2.55).

Progress is computed from the linked records (FR2.56, PLAN 5.2); nothing typed in counts as progress. The figures
written in the order sheets ("first PD 2, remaining 0") are kept in the ``reported_*`` columns, shown beside the
computed progress and never added to it (FR2.57). Order terms, with any prices, are for administrators only (FR2.58).

States (SRS §3.12.9): New, In progress, Completed, Closed (partly delivered, with a reason; DEC-182, migration 065),
Cancelled (with a reason). An imported order takes the state its
sheet records; the sheet's words stay in ``status_recorded``.
"""
from datetime import date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, SmallInteger, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import OrganizationScopedMixin, VersionedMixin
from app.services import semen

if TYPE_CHECKING:
    from app.models.client import Client
    from app.models.user import User

ORDER_STATES = ("New", "In progress", "Completed", "Closed", "Cancelled")
SUPPLIERS = ("Client", "Programme")
# What counts as a delivered pregnancy (migration 034, DEC-108): pregnant at the first check, at the second check, or at
# a check at least ``delivered_min_days`` after the transfer or insemination. None: delivered is not computed.
DELIVERED_BASES = ("First check", "Second check", "Days after")


class ClientOrder(OrganizationScopedMixin, VersionedMixin, Base):
    __tablename__ = "client_orders"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_client_orders_org_code"),
        Index("uq_client_orders_tracking_code", "tracking_code", unique=True),  # DEC-191, migration 072
        CheckConstraint("status IN ('New', 'In progress', 'Completed', 'Closed', 'Cancelled')", name="ck_client_orders_status"),
        CheckConstraint("storage_months IS NULL OR storage_months = 0 OR storage_months BETWEEN 6 AND 36",
                        name="ck_client_orders_storage_months"),
        CheckConstraint("status <> 'Cancelled' OR cancel_reason IS NOT NULL", name="ck_client_orders_cancel_reason"),
        CheckConstraint("status <> 'Closed' OR close_reason IS NOT NULL", name="ck_client_orders_close_reason"),
        CheckConstraint("pregnancies_ordered IS NULL OR pregnancies_ordered >= 0", name="ck_client_orders_ordered"),
        CheckConstraint("leftover_told_way IS NULL OR leftover_told_way IN ('WhatsApp', 'Email', 'Phone call', 'In person')",
                        name="ck_client_orders_leftover_told_way"),
        *(CheckConstraint(f"{column} IS NULL OR {column} IN ('Client', 'Programme')", name=f"ck_client_orders_{column}")
          for column in ("donor_supplied_by", "semen_supplied_by", "recipients_supplied_by")),
        CheckConstraint("delivered_basis IS NULL OR delivered_basis IN ('First check', 'Second check', 'Days after')",
                        name="ck_client_orders_delivered_basis"),
        # A CASE: a CHECK passes on NULL, and the AND/OR form let "Days after" stand with no days (migration 034).
        CheckConstraint("CASE WHEN delivered_basis = 'Days after' "
                        "THEN delivered_min_days IS NOT NULL AND delivered_min_days BETWEEN 1 AND 300 "
                        "ELSE delivered_min_days IS NULL END",
                        name="ck_client_orders_delivered_min_days"),
        # DEC-176 (migration 064): a shortfall is made up by the order's frozen embryos or by another OPU, with its day.
        CheckConstraint("CASE WHEN shortfall_plan IS NULL THEN true "
                        "WHEN shortfall_plan = 'Another OPU' THEN another_opu_on IS NOT NULL "
                        "ELSE shortfall_plan = 'Frozen embryos' END",
                        name="ck_client_orders_shortfall_plan"),
    )

    order_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # CO-<year>-<nn>, given by the server when an order is made (app/services/order_codes.py, migration 061); an
    # imported order keeps the dataset's id (ORD-...). Unique in the organization when set.
    code: Mapped[Optional[str]] = mapped_column(String(50))
    # DEC-191: the ID the client follows the order with on the public page, TRK-XXXX-XXXX-XXXX, random, given by the
    # server (app/services/order_tracking.py), unique across the database; administrators only see it.
    tracking_code: Mapped[Optional[str]] = mapped_column(String(20))
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.client_id"), nullable=False, index=True)
    order_date: Mapped[Optional[date]] = mapped_column(Date)
    pregnancies_ordered: Mapped[Optional[int]] = mapped_column(Integer)
    # What counts as a delivered pregnancy, e.g. "confirmed at the second check" or "3 months of gestation".
    delivered_definition: Mapped[Optional[str]] = mapped_column(Text)
    # The same, in a form the records can be checked against (migration 034): see DELIVERED_BASES.
    delivered_basis: Mapped[Optional[str]] = mapped_column(String(20))
    delivered_min_days: Mapped[Optional[int]] = mapped_column(Integer)
    donor_supplied_by: Mapped[Optional[str]] = mapped_column(String(20))
    semen_supplied_by: Mapped[Optional[str]] = mapped_column(String(20))
    recipients_supplied_by: Mapped[Optional[str]] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="New", server_default="New")
    status_recorded: Mapped[Optional[str]] = mapped_column(Text)
    cancel_reason: Mapped[Optional[str]] = mapped_column(Text)
    # Why an order was closed with fewer pregnancies delivered than ordered (DEC-182, migration 065).
    close_reason: Mapped[Optional[str]] = mapped_column(Text)
    # The order's terms as written, with any prices: administrators only (FR2.58).
    terms_recorded: Mapped[Optional[str]] = mapped_column(Text)
    summary_line: Mapped[Optional[int]] = mapped_column(SmallInteger)
    # Figures written in the sheets (FR2.57): shown beside the computed progress, never added to it.
    reported_first_check: Mapped[Optional[int]] = mapped_column(Integer)
    reported_second_check: Mapped[Optional[int]] = mapped_column(Integer)
    reported_remaining: Mapped[Optional[int]] = mapped_column(Integer)
    # SRS FR3.18 (migration 061, owner 10 December): how many months the client's embryos are stored: 0 means they
    # are not frozen, else 6 to 36 (6 when a new order gives none). Empty on older orders: the default (Appendix F).
    storage_months: Mapped[Optional[int]] = mapped_column(SmallInteger)
    # The breeds the order asks for, from the breed list (migration 061): the donor's, the sire's and the recipients'.
    donor_breed: Mapped[Optional[str]] = mapped_column(String(100))
    sire_breed: Mapped[Optional[str]] = mapped_column(String(100))
    recipient_breed: Mapped[Optional[str]] = mapped_column(String(100))
    # Started by an administrator (migration 062, DEC-173): the day the first work (OPU, or insemination) is planned,
    # the account it is for, and who started it when. Its first work is on the worklist until a record serves it.
    planned_start_on: Mapped[Optional[date]] = mapped_column(Date)
    assigned_to_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id", name="fk_client_orders_assigned_to"))
    started_at: Mapped[Optional[datetime]] = mapped_column()
    started_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id", name="fk_client_orders_started_by"))
    # Its follow-up (migration 064, DEC-176): how a shortfall is made up (the order's frozen embryos, or another OPU on
    # its day, for a person), and when the client was told that the embryos left over without storage are discarded.
    shortfall_plan: Mapped[Optional[str]] = mapped_column(String(20))
    shortfall_planned_at: Mapped[Optional[datetime]] = mapped_column()
    shortfall_planned_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.user_id", name="fk_client_orders_shortfall_by"))
    another_opu_on: Mapped[Optional[date]] = mapped_column(Date)
    another_opu_for_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.user_id", name="fk_client_orders_another_opu_for"))
    leftover_told_on: Mapped[Optional[date]] = mapped_column(Date)
    leftover_told_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.user_id", name="fk_client_orders_leftover_told_by"))
    leftover_told_way: Mapped[Optional[str]] = mapped_column(String(20))  # DEC-187: how, and the words sent
    leftover_told_text: Mapped[Optional[str]] = mapped_column(Text)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    source_reference: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    client: Mapped["Client"] = relationship()
    assigned_to: Mapped[Optional["User"]] = relationship(foreign_keys=[assigned_to_id])
    lines: Mapped[list["ClientOrderLine"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", passive_deletes=True)


class ClientOrderLine(OrganizationScopedMixin, VersionedMixin, Base):
    __tablename__ = "client_order_lines"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_client_order_lines_org_code"),
        CheckConstraint("purpose IS NULL OR purpose IN ('Embryo transfer', 'Insemination')",
                        name="ck_client_order_lines_purpose"),
        CheckConstraint("semen_type IS NULL OR semen_type IN ('Conventional', 'Sexed')",
                        name="ck_client_order_lines_semen_type"),
        CheckConstraint("quantity IS NULL OR quantity >= 0", name="ck_client_order_lines_quantity"),
        CheckConstraint(semen.SQL_VALUES, name="ck_client_order_lines_sorted_sex"),
        CheckConstraint(semen.SQL_MATCHES, name="ck_client_order_lines_sorted_sex_semen"),
    )

    line_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[Optional[str]] = mapped_column(String(60))
    order_id: Mapped[int] = mapped_column(ForeignKey("client_orders.order_id", ondelete="CASCADE"), nullable=False,
                                          index=True)
    line_number: Mapped[Optional[int]] = mapped_column(Integer)
    line_type_recorded: Mapped[Optional[str]] = mapped_column(String(120))
    # Embryo transfer or insemination, where the sheet says which.
    purpose: Mapped[Optional[str]] = mapped_column(String(20))
    donor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("donors.donor_id"))
    # As written; one sheet wrote a 197-character note in the dam column, so no length limit.
    dam_recorded: Mapped[Optional[str]] = mapped_column(Text)
    sire_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sires.sire_id"))
    sire_recorded: Mapped[Optional[str]] = mapped_column(Text)
    semen_type: Mapped[Optional[str]] = mapped_column(String(20))
    # SRS FR2.54, DR-7 (migration 047): Female or Male for sexed semen, Not sorted for conventional.
    sorted_sex: Mapped[Optional[str]] = mapped_column(String(12))
    quantity: Mapped[Optional[int]] = mapped_column(Integer)
    status_recorded: Mapped[Optional[str]] = mapped_column(String(120))
    reported_pregnancies: Mapped[Optional[int]] = mapped_column(Integer)
    reported_replacements: Mapped[Optional[int]] = mapped_column(Integer)
    reported_aborted: Mapped[Optional[int]] = mapped_column(Integer)
    reported_pending: Mapped[Optional[int]] = mapped_column(Integer)
    reported_embryos_in_stock: Mapped[Optional[int]] = mapped_column(Integer)
    et_date_recorded: Mapped[Optional[date]] = mapped_column(Date)
    recipient_tag_recorded: Mapped[Optional[str]] = mapped_column(String(50))
    days_in_pregnancy_recorded: Mapped[Optional[int]] = mapped_column(Integer)
    client_on_line: Mapped[Optional[str]] = mapped_column(String(20))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    source_reference: Mapped[Optional[str]] = mapped_column(Text)

    order: Mapped["ClientOrder"] = relationship(back_populates="lines")
