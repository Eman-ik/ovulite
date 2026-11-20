"""Every client report produced, kept as it was produced (SRS FR10.15; Phase 1 step 23).

`client_reports` keeps each report's bytes and SHA-256, its client (and order), its number among the client's reports,
the release that built it, who produced it and when, and once recorded when it was sent, to whom and by whom. Nothing
is moved from elsewhere: no report was kept before.

Revision ID: 040_client_reports
Revises: 039_natural_heat
"""

import sqlalchemy as sa
from alembic import op

revision = "040_client_reports"
down_revision = "039_natural_heat"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_reports",
        sa.Column("report_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.client_id"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("client_orders.order_id"), nullable=True),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("format", sa.String(4), nullable=False),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("media_type", sa.String(50), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("release", sa.String(20), nullable=False),
        sa.Column("produced_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id"), nullable=True),
        sa.Column("produced_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.Column("sent_to", sa.Text(), nullable=True),
        sa.Column("sent_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id"), nullable=True),
        sa.UniqueConstraint("client_id", "number", name="uq_client_reports_client_number"),
        sa.CheckConstraint("format IN ('pdf', 'csv')", name="ck_client_reports_format"),
        sa.CheckConstraint("(sent_at IS NULL) = (sent_to IS NULL)", name="ck_client_reports_sent"),
    )
    op.create_index("ix_client_reports_organization_id", "client_reports", ["organization_id"])
    op.create_index("ix_client_reports_client_id", "client_reports", ["client_id"])


def downgrade() -> None:
    op.drop_index("ix_client_reports_client_id", table_name="client_reports")
    op.drop_index("ix_client_reports_organization_id", table_name="client_reports")
    op.drop_table("client_reports")
