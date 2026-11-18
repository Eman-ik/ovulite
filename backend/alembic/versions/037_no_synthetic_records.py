"""No synthetic data in the records (SRS FR7.26; the Must gaps, step 18).

Synthetic demonstration data (an import declared ``synthetic_demo``) stays in the import's staging: committing such a
batch inserts nothing (``canonical_intake.commit``). These two rules make that a property of the database, so no
screen that reads the records (dashboards, analytics, the results pages, the case pages, the models' inputs) can show
a synthetic row: a transfer's provenance and its case metadata may not say ``synthetic_demo``. The one screen that
shows synthetic rows, the import's staging, says so on the page.

Refused, with the count, when a row already says so (none does in the development database: 931 ``real_internal``).

Revision ID: 037_no_synthetic_records
Revises: 036_grader_answer
"""

import sqlalchemy as sa
from alembic import op

revision = "037_no_synthetic_records"
down_revision = "036_grader_answer"
branch_labels = None
depends_on = None

RULES = (("transfer_provenance", "ck_transfer_provenance_not_synthetic"),
         ("case_metadata", "ck_case_metadata_not_synthetic"))
NOT_SYNTHETIC = "source_type <> 'synthetic_demo'"


def upgrade() -> None:
    bind = op.get_bind()
    for table, _ in RULES:
        found = bind.execute(sa.text(f"SELECT COUNT(*) FROM {table} WHERE source_type = 'synthetic_demo'")).scalar()
        if found:
            raise RuntimeError(f"Upgrade refused: {found} {table} row(s) say synthetic_demo. Synthetic data belongs in "
                               "the import's staging; remove those records first.")
    for table, name in RULES:
        with op.batch_alter_table(table) as batch:
            batch.create_check_constraint(name, NOT_SYNTHETIC)


def downgrade() -> None:
    for table, name in RULES:
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(name, type_="check")
