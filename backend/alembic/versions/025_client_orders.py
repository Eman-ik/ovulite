"""Client orders and their lines (PLAN step 3.2; the owner's go-ahead on 15 November 2026, DEC-97; SRS FR2.53 to
FR2.59).

The workbook's 20 orders and 379 order lines had no table. Two: the order (client, pregnancies ordered, state, terms
as written, and the figures its sheet reports) and its lines (pairings or single ordered pregnancies). Transfers and
inseminations link to the line they serve. The rows come from the importer; a migration does not read dataset files.

Revision ID: 025_client_orders
Revises: 024_inseminations
"""

import sqlalchemy as sa
from alembic import op

revision = "025_client_orders"
down_revision = "024_inseminations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_orders",
        sa.Column("order_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("code", sa.String(50)),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.client_id"), nullable=False),
        sa.Column("order_date", sa.Date()),
        sa.Column("pregnancies_ordered", sa.Integer()),
        sa.Column("delivered_definition", sa.Text()),
        sa.Column("donor_supplied_by", sa.String(20)),
        sa.Column("semen_supplied_by", sa.String(20)),
        sa.Column("recipients_supplied_by", sa.String(20)),
        sa.Column("status", sa.String(20), nullable=False, server_default="New"),
        sa.Column("status_recorded", sa.Text()),
        sa.Column("cancel_reason", sa.Text()),
        sa.Column("terms_recorded", sa.Text()),
        sa.Column("summary_line", sa.SmallInteger()),
        sa.Column("reported_first_check", sa.Integer()),
        sa.Column("reported_second_check", sa.Integer()),
        sa.Column("reported_remaining", sa.Integer()),
        sa.Column("notes", sa.Text()),
        sa.Column("source_reference", sa.Text()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "code", name="uq_client_orders_org_code"),
        sa.CheckConstraint("status IN ('New', 'In progress', 'Completed', 'Cancelled')", name="ck_client_orders_status"),
        sa.CheckConstraint("status <> 'Cancelled' OR cancel_reason IS NOT NULL", name="ck_client_orders_cancel_reason"),
        sa.CheckConstraint("pregnancies_ordered IS NULL OR pregnancies_ordered >= 0", name="ck_client_orders_ordered"),
        *(sa.CheckConstraint(f"{column} IS NULL OR {column} IN ('Client', 'Programme')",
                             name=f"ck_client_orders_{column}")
          for column in ("donor_supplied_by", "semen_supplied_by", "recipients_supplied_by")),
    )
    op.create_index("ix_client_orders_organization_id", "client_orders", ["organization_id"])
    op.create_index("ix_client_orders_client_id", "client_orders", ["client_id"])

    op.create_table(
        "client_order_lines",
        sa.Column("line_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("code", sa.String(60)),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("client_orders.order_id", ondelete="CASCADE"), nullable=False),
        sa.Column("line_number", sa.Integer()),
        sa.Column("line_type_recorded", sa.String(120)),
        sa.Column("purpose", sa.String(20)),
        sa.Column("donor_id", sa.Integer(), sa.ForeignKey("donors.donor_id")),
        sa.Column("dam_recorded", sa.Text()),
        sa.Column("sire_id", sa.Integer(), sa.ForeignKey("sires.sire_id")),
        sa.Column("sire_recorded", sa.Text()),
        sa.Column("semen_type", sa.String(20)),
        sa.Column("quantity", sa.Integer()),
        sa.Column("status_recorded", sa.String(120)),
        sa.Column("reported_pregnancies", sa.Integer()),
        sa.Column("reported_replacements", sa.Integer()),
        sa.Column("reported_aborted", sa.Integer()),
        sa.Column("reported_pending", sa.Integer()),
        sa.Column("reported_embryos_in_stock", sa.Integer()),
        sa.Column("et_date_recorded", sa.Date()),
        sa.Column("recipient_tag_recorded", sa.String(50)),
        sa.Column("days_in_pregnancy_recorded", sa.Integer()),
        sa.Column("client_on_line", sa.String(20)),
        sa.Column("notes", sa.Text()),
        sa.Column("source_reference", sa.Text()),
        sa.UniqueConstraint("organization_id", "code", name="uq_client_order_lines_org_code"),
        sa.CheckConstraint("purpose IS NULL OR purpose IN ('Embryo transfer', 'Insemination')",
                           name="ck_client_order_lines_purpose"),
        sa.CheckConstraint("semen_type IS NULL OR semen_type IN ('Conventional', 'Sexed')",
                           name="ck_client_order_lines_semen_type"),
        sa.CheckConstraint("quantity IS NULL OR quantity >= 0", name="ck_client_order_lines_quantity"),
    )
    op.create_index("ix_client_order_lines_organization_id", "client_order_lines", ["organization_id"])
    op.create_index("ix_client_order_lines_order_id", "client_order_lines", ["order_id"])

    for table in ("et_transfers", "insemination_cycles"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("order_line_id", sa.Integer()))
            batch.create_foreign_key(f"fk_{table}_order_line_id", "client_order_lines", ["order_line_id"], ["line_id"])
            batch.create_index(f"ix_{table}_order_line_id", ["order_line_id"])


def downgrade() -> None:
    for table in ("insemination_cycles", "et_transfers"):
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_order_line_id")
            batch.drop_constraint(f"fk_{table}_order_line_id", type_="foreignkey")
            batch.drop_column("order_line_id")
    op.drop_table("client_order_lines")
    op.drop_table("client_orders")
