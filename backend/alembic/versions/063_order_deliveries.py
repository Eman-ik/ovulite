"""An order's handovers (owner, 10 December 2026; DEC-175, phase 4 of the order-driven flow).

The programme's commitment is a pregnancy confirmed at the second check (PC2): the order's ``delivered_basis``, shown
as "Confirmed (PC2)". A handover is the administrator's record that a confirmed pregnancy was handed to the client:
which transfer or insemination, on which day, by whom. It is voided with a reason, never deleted, and a pregnancy is
handed over once (a partial unique index on each kind, among the records not voided).

Revision ID: 063_order_deliveries
Revises: 062_order_start
"""

import sqlalchemy as sa
from alembic import op

revision = "063_order_deliveries"
down_revision = "062_order_start"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "order_deliveries",
        sa.Column("delivery_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("client_orders.order_id"), nullable=False),
        sa.Column("transfer_id", sa.Integer(), sa.ForeignKey("et_transfers.transfer_id")),
        sa.Column("cycle_id", sa.Integer(), sa.ForeignKey("insemination_cycles.cycle_id")),
        sa.Column("delivered_on", sa.Date(), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("recorded_by_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("voided_at", sa.DateTime(timezone=True)),
        sa.Column("void_reason", sa.Text()),
        sa.Column("voided_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.CheckConstraint("(transfer_id IS NULL) <> (cycle_id IS NULL)", name="ck_order_deliveries_one_record"),
    )
    op.create_index("ix_order_deliveries_organization_id", "order_deliveries", ["organization_id"])
    op.create_index("ix_order_deliveries_order_id", "order_deliveries", ["order_id"])
    op.create_index("uq_order_deliveries_transfer", "order_deliveries", ["transfer_id"], unique=True,
                    postgresql_where=sa.text("transfer_id IS NOT NULL AND voided_at IS NULL"),
                    sqlite_where=sa.text("transfer_id IS NOT NULL AND voided_at IS NULL"))
    op.create_index("uq_order_deliveries_cycle", "order_deliveries", ["cycle_id"], unique=True,
                    postgresql_where=sa.text("cycle_id IS NOT NULL AND voided_at IS NULL"),
                    sqlite_where=sa.text("cycle_id IS NOT NULL AND voided_at IS NULL"))


def downgrade() -> None:
    op.drop_index("uq_order_deliveries_cycle", table_name="order_deliveries")
    op.drop_index("uq_order_deliveries_transfer", table_name="order_deliveries")
    op.drop_index("ix_order_deliveries_order_id", table_name="order_deliveries")
    op.drop_index("ix_order_deliveries_organization_id", table_name="order_deliveries")
    op.drop_table("order_deliveries")
