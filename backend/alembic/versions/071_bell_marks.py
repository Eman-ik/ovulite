"""What each person has cleared from the bell, kept on the server (the review's item 15, DEC-190).

* bell_marks: one row per account, the keys of the alerts, checks and order steps cleared or marked seen, and the
  counts cleared. Until now the bell kept them in the browser only, so another computer showed everything again.

Revision ID: 071_bell_marks
Revises: 070_embryo_codes
"""

import sqlalchemy as sa
from alembic import op

revision = "071_bell_marks"
down_revision = "070_embryo_codes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bell_marks",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("marks", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_bell_marks_organization_id", "bell_marks", ["organization_id"])


def downgrade() -> None:
    op.drop_index("ix_bell_marks_organization_id", table_name="bell_marks")
    op.drop_table("bell_marks")
