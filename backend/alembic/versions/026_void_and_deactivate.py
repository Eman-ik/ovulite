"""Void instead of delete; deactivate instead of delete (PLAN step 3.2; the owner's go-ahead on 15 November 2026,
DEC-98; SRS FR2.13, FR2.47, DR-12, DR-34).

Clinical records (transfers, embryos, OPU sessions, IVF batches, treatment logs, pregnancy checks) were deleted for good.
They get ``voided_at``, ``voided_by_user_id`` and ``void_reason``: a record entered in error is voided with a reason and
left out of every statistic, never removed. Records that history refers to (donors, sires, recipients, protocols) get
``active``: a delete deactivates them. Technicians, sites and users already had it. No existing row changes. The rule
of one pregnancy check per transfer per day becomes a partial unique index that skips voided checks, so a voided check
does not block entering the right one on its date.

Revision ID: 026_void_and_deactivate
Revises: 025_client_orders
"""

import sqlalchemy as sa
from alembic import op

revision = "026_void_and_deactivate"
down_revision = "025_client_orders"
branch_labels = None
depends_on = None

VOIDABLE = ("et_transfers", "embryos", "opu_sessions", "ivf_batches", "protocol_logs", "pregnancy_checks")
DEACTIVATABLE = ("donors", "sires", "recipients", "protocols")


def upgrade() -> None:
    for table in VOIDABLE:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("voided_at", sa.DateTime(timezone=True)))
            batch.add_column(sa.Column("void_reason", sa.Text()))
            batch.add_column(sa.Column("voided_by_user_id", sa.Integer()))
            batch.create_foreign_key(f"fk_{table}_voided_by_user_id", "users", ["voided_by_user_id"], ["user_id"])
    # One live diagnosis per transfer per day: a voided check must not block entering the right one on its date.
    op.drop_constraint("uq_pregnancy_checks_transfer_date", "pregnancy_checks", type_="unique")
    op.create_index("uq_pregnancy_checks_transfer_date", "pregnancy_checks", ["transfer_id", "check_date"], unique=True,
                    postgresql_where=sa.text("voided_at IS NULL"))
    for table in DEACTIVATABLE:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    bind = op.get_bind()
    voided = sum(bind.execute(sa.text(f"SELECT count(*) FROM {table} WHERE voided_at IS NOT NULL")).scalar()
                 for table in VOIDABLE)
    if voided:
        raise RuntimeError(f"{voided} records are voided. Downgrading would bring them back into every statistic; "
                           "deal with them first.")
    inactive = sum(bind.execute(sa.text(f"SELECT count(*) FROM {table} WHERE NOT active")).scalar()
                   for table in DEACTIVATABLE)
    if inactive:
        raise RuntimeError(f"{inactive} records are deactivated. Downgrading would make them active again; "
                           "deal with them first.")
    for table in DEACTIVATABLE:
        with op.batch_alter_table(table) as batch:
            batch.drop_column("active")
    op.drop_index("uq_pregnancy_checks_transfer_date", table_name="pregnancy_checks")
    op.create_unique_constraint("uq_pregnancy_checks_transfer_date", "pregnancy_checks", ["transfer_id", "check_date"])
    for table in VOIDABLE:
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(f"fk_{table}_voided_by_user_id", type_="foreignkey")
            batch.drop_column("voided_by_user_id")
            batch.drop_column("void_reason")
            batch.drop_column("voided_at")
