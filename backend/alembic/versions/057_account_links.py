"""Emailed links: a new password, or confirming a sign-up's address (SRS FR1.10, FR1.24; DEC-153).

* account_links: each is used once and expires; only its digest is kept. A sign-up whose address is not confirmed yet has the membership
  status "unverified" (a String column, so nothing to migrate), which the approval queue does not list.

Revision ID: 057_account_links
Revises: 056_matching
"""

import sqlalchemy as sa
from alembic import op

revision = "057_account_links"
down_revision = "056_matching"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account_links",
        sa.Column("link_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.user_id"), nullable=False),
        sa.Column("purpose", sa.String(10), nullable=False),
        sa.Column("token_digest", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("purpose IN ('reset', 'confirm')", name="ck_account_links_purpose"),
    )
    op.create_index("ix_account_links_user_id", "account_links", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_account_links_user_id", table_name="account_links")
    op.drop_table("account_links")
