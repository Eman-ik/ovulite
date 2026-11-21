"""Pressing Save twice, or retrying after a timeout, never creates two records (SRS REL-9; Phase 2 step 31).

`submission_keys` holds each write's `Idempotency-Key` per user with the answer it got, for a day: the same key again
gets the same answer, and one still being saved is waited for (app/middleware/idempotency.py).

Revision ID: 044_submission_keys
Revises: 043_grading_provenance
"""

import sqlalchemy as sa
from alembic import op

revision = "044_submission_keys"
down_revision = "043_grading_provenance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "submission_keys",
        sa.Column("submission_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("key", sa.String(128), nullable=False),
        sa.Column("method", sa.String(10), nullable=False),
        sa.Column("path", sa.String(1000), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("response_body", sa.LargeBinary(), nullable=True),
        sa.Column("content_type", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "key", name="uq_submission_user_key"),
    )
    op.create_index("ix_submission_keys_created_at", "submission_keys", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_submission_keys_created_at", table_name="submission_keys")
    op.drop_table("submission_keys")
