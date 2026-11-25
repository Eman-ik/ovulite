"""A visitor's question from the public results page (SRS FR1.25; DEC-150).

* public_inquiries: name, email, phone with its country, the question, and whether an administrator handled it. A visitor has
  no account, so nothing here points at a user but who handled it.

Revision ID: 055_public_inquiries
Revises: 054_phase_7g
"""

import sqlalchemy as sa
from alembic import op

revision = "055_public_inquiries"
down_revision = "054_phase_7g"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "public_inquiries",
        sa.Column("inquiry_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("email", sa.String(200), nullable=False),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="Open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("handled_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("handled_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('Open', 'Handled')", name="ck_public_inquiries_status"),
    )
    op.create_index("ix_public_inquiries_organization_id", "public_inquiries", ["organization_id"])


def downgrade() -> None:
    op.drop_index("ix_public_inquiries_organization_id", table_name="public_inquiries")
    op.drop_table("public_inquiries")
