"""The configurable values as the application started with them (SRS MAINT-8; Phase 1 step 24).

`configuration_snapshots` keeps, when the values differ from the last record, the release, the time, every value and
which changed (before, after). The application writes the first record when it next starts.

Revision ID: 041_configuration_snapshots
Revises: 040_client_reports
"""

import sqlalchemy as sa
from alembic import op

revision = "041_configuration_snapshots"
down_revision = "040_client_reports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "configuration_snapshots",
        sa.Column("snapshot_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("recorded_at", sa.DateTime(), nullable=False),
        sa.Column("release", sa.String(20), nullable=False),
        sa.Column("config_values", sa.JSON(), nullable=False),
        sa.Column("changed", sa.JSON(), nullable=False),
        sa.Column("first", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_table("configuration_snapshots")
