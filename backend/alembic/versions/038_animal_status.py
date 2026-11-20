"""An animal's status: Active, Sold or moved, Died or Culled, with its date and reason (SRS FR2.27; the Must gaps, step 21).

Donors, recipients and sires get `status` (Active for every existing row: none is recorded otherwise in the
development database), `status_date` and `status_reason`, with two rules: a known status, and a date and a reason for
every status but Active. `animal_status_changes` keeps every change. An animal that is not Active cannot be scheduled
(OPU, synchronization, insemination, transfer) from its status date on; its history stays (app/services/animal_status.py).

Revision ID: 038_animal_status
Revises: 037_no_synthetic_records
"""

import sqlalchemy as sa
from alembic import op

revision = "038_animal_status"
down_revision = "037_no_synthetic_records"
branch_labels = None
depends_on = None

TABLES = ("donors", "recipients", "sires")
STATUSES = ("Active", "Sold or moved", "Died", "Culled")
KNOWN = "status IN (" + ", ".join(f"'{s}'" for s in STATUSES) + ")"
DATED = ("(CASE WHEN status = 'Active' THEN 1 WHEN status_date IS NOT NULL AND status_reason IS NOT NULL THEN 1 "
         "ELSE 0 END) = 1")


def upgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("status", sa.String(20), nullable=False, server_default="Active"))
            batch.add_column(sa.Column("status_date", sa.Date(), nullable=True))
            batch.add_column(sa.Column("status_reason", sa.Text(), nullable=True))
            batch.create_check_constraint(f"ck_{table}_status", KNOWN)
            batch.create_check_constraint(f"ck_{table}_status_dated", DATED)
    op.create_table(
        "animal_status_changes",
        sa.Column("change_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("animal_kind", sa.String(10), nullable=False),
        sa.Column("animal_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("status_date", sa.Date(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("changed_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id"), nullable=True),
        sa.Column("changed_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("animal_kind IN ('donor', 'recipient', 'sire')", name="ck_animal_status_changes_kind"),
        sa.CheckConstraint(KNOWN, name="ck_animal_status_changes_status"),
    )
    op.create_index("ix_animal_status_changes_organization_id", "animal_status_changes", ["organization_id"])
    op.create_index("ix_animal_status_changes_animal_id", "animal_status_changes", ["animal_id"])


def downgrade() -> None:
    op.drop_index("ix_animal_status_changes_animal_id", table_name="animal_status_changes")
    op.drop_index("ix_animal_status_changes_organization_id", table_name="animal_status_changes")
    op.drop_table("animal_status_changes")
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(f"ck_{table}_status_dated", type_="check")
            batch.drop_constraint(f"ck_{table}_status", type_="check")
            batch.drop_column("status_reason")
            batch.drop_column("status_date")
            batch.drop_column("status")
