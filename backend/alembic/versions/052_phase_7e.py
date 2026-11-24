"""Phase 7e: visits to the public pages, by page and day (SRS FR7.34; DEC-143).

Only the page and the day, never the visitor: no address, browser, account or identifier (BR7.34).

Revision ID: 052_phase_7e
Revises: 051_phase_7d
"""

import sqlalchemy as sa
from alembic import op

revision = "052_phase_7e"
down_revision = "051_phase_7d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "public_page_visits",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("page", sa.String(20), primary_key=True),
        sa.Column("visits", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("visits >= 0", name="ck_public_page_visits_visits"),
        sa.CheckConstraint("page IN ('home', 'results', 'login', 'signup')", name="ck_public_page_visits_page"),
    )


def downgrade() -> None:
    op.drop_table("public_page_visits")
