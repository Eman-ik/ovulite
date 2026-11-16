"""Record versions (PLAN step 3.2; the owner's go-ahead, "go ahead", on 16 November 2026, DEC-100; SRS REL-8, AT-38).

When two people edited the same record, the later save replaced the earlier one without a word. Every record people
edit gets ``version``, raised by each change: a save made from an older version is refused with who changed the record
and when. Existing rows start at 1. Accounts are not versioned: every sign-in updates them.

Revision ID: 028_record_versions
Revises: 027_record_corrections
"""

import sqlalchemy as sa
from alembic import op

revision = "028_record_versions"
down_revision = "027_record_corrections"
branch_labels = None
depends_on = None

VERSIONED = ("et_transfers", "pregnancy_checks", "calving_records", "embryos", "embryo_observations", "opu_sessions",
             "ivf_batches", "ivm_batches", "protocol_logs", "synchronization_enrollments", "recipient_evaluations",
             "donors", "sires", "recipients", "protocols", "protocol_steps", "technicians", "laboratories", "clients")


def upgrade() -> None:
    for table in VERSIONED:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("version", sa.Integer(), nullable=False, server_default="1"))


def downgrade() -> None:
    # Nothing is lost but the count of changes; the records themselves are untouched.
    for table in VERSIONED:
        with op.batch_alter_table(table) as batch:
            batch.drop_column("version")
