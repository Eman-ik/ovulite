"""Embryo-recipient matching (SRS Module 11, FR11.4 to FR11.11; DEC-152).

* match_recommendations: the shortlist as it was shown, with the model that made it, and what a person chose: the first, another one
  with its reason, or none with its reason. A choice records no transfer (FR11.10).

Revision ID: 056_matching
Revises: 055_public_inquiries
"""

import sqlalchemy as sa
from alembic import op

revision = "056_matching"
down_revision = "055_public_inquiries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "match_recommendations",
        sa.Column("recommendation_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("embryo_id", sa.Integer(), sa.ForeignKey("embryos.embryo_id"), nullable=False),
        sa.Column("planned_for", sa.Date(), nullable=False),
        sa.Column("filters", sa.JSON(), nullable=False),
        sa.Column("pool_size", sa.Integer(), nullable=False),
        sa.Column("left_out", sa.JSON(), nullable=False),
        sa.Column("ranked", sa.JSON(), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("model_name", sa.String(100), nullable=False),
        sa.Column("model_version", sa.String(50)),
        sa.Column("model_sha256", sa.String(64)),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("status", sa.String(12), nullable=False, server_default="Suggested"),
        sa.Column("chosen_recipient_id", sa.Integer(), sa.ForeignKey("recipients.recipient_id")),
        sa.Column("chosen_rank", sa.Integer()),
        sa.Column("choice_reason", sa.Text()),
        sa.Column("decided_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('Suggested', 'Approved', 'Overridden', 'Declined')", name="ck_match_recommendations_status"),
        sa.CheckConstraint("CASE WHEN status = 'Suggested' THEN decided_at IS NULL AND chosen_recipient_id IS NULL "
                           "WHEN status = 'Approved' THEN decided_at IS NOT NULL AND chosen_recipient_id IS NOT NULL "
                           "WHEN status = 'Overridden' THEN decided_at IS NOT NULL AND chosen_recipient_id IS NOT NULL AND choice_reason IS NOT NULL "
                           "ELSE decided_at IS NOT NULL AND chosen_recipient_id IS NULL AND choice_reason IS NOT NULL END",
                           name="ck_match_recommendations_decision"),
    )
    op.create_index("ix_match_recommendations_organization_id", "match_recommendations", ["organization_id"])
    op.create_index("ix_match_recommendations_embryo_id", "match_recommendations", ["embryo_id"])


def downgrade() -> None:
    op.drop_index("ix_match_recommendations_embryo_id", table_name="match_recommendations")
    op.drop_index("ix_match_recommendations_organization_id", table_name="match_recommendations")
    op.drop_table("match_recommendations")
