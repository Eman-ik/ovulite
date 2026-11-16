"""Corrections with a reason (PLAN step 3.2; the owner's go-ahead, "go", on 15 November 2026, DEC-99; SRS FR2.46).

Changing a recorded outcome, a date, an animal link or the ET number of a clinical record overwrote it with no reason
and kept no old value (the audit trail keeps field names only). ``record_corrections`` keeps each corrected field: the
record, its case, the old and new value, the reason, who and when. No existing row changes.

Revision ID: 027_record_corrections
Revises: 026_void_and_deactivate
"""

import sqlalchemy as sa
from alembic import op

revision = "027_record_corrections"
down_revision = "026_void_and_deactivate"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "record_corrections",
        sa.Column("correction_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("record_type", sa.String(40), nullable=False),
        sa.Column("record_id", sa.Integer(), nullable=False),
        sa.Column("transfer_id", sa.Integer(), sa.ForeignKey("et_transfers.transfer_id")),
        sa.Column("field", sa.String(60), nullable=False),
        sa.Column("old_value", sa.Text()),
        sa.Column("new_value", sa.Text()),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("corrected_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("corrected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_record_corrections_organization_id", "record_corrections", ["organization_id"])
    op.create_index("ix_record_corrections_transfer_id", "record_corrections", ["transfer_id"])
    op.create_index("ix_record_corrections_record", "record_corrections", ["organization_id", "record_type", "record_id"])


def downgrade() -> None:
    kept = op.get_bind().execute(sa.text("SELECT count(*) FROM record_corrections")).scalar()
    if kept:
        raise RuntimeError(f"{kept} corrections are recorded. Downgrading would lose their old values and reasons; "
                           "deal with them first.")
    op.drop_table("record_corrections")
