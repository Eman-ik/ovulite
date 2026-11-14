"""Losses and calvings without a date (schema proposal change 2; approved by the owner on 14 November 2026, DEC-94).

The register records 12 pregnancy losses only as an age ("Abort 152 days") and 10 calvings with no date at all, and
``calving_records.calving_date`` was required, so none of the 22 could be stored. The date becomes optional;
``date_basis`` says whether one was recorded, and ``recorded_as`` keeps the register's words. **No date is estimated**:
"Abort 152 days" added to the transfer date would look like a recorded date, and the owner could not say what the
number counts from (the two records it was checked against were already open at their second check).

Downgrade refuses while any record has no date.

Revision ID: 022_undated_outcomes
Revises: 021_opu_session_donors
"""

import sqlalchemy as sa
from alembic import op

revision = "022_undated_outcomes"
down_revision = "021_opu_session_donors"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("calving_records") as batch:
        batch.add_column(sa.Column("date_basis", sa.String(20), nullable=False, server_default="recorded"))
        batch.add_column(sa.Column("recorded_as", sa.String(200)))
        batch.alter_column("calving_date", existing_type=sa.Date(), nullable=True)
        batch.create_check_constraint("ck_calving_records_date_basis", "date_basis IN ('recorded', 'not_recorded')")
        batch.create_check_constraint("ck_calving_records_date_matches_basis",
                                      "(calving_date IS NOT NULL) = (date_basis = 'recorded')")


def downgrade() -> None:
    undated = op.get_bind().execute(sa.text("SELECT count(*) FROM calving_records WHERE calving_date IS NULL")).scalar()
    if undated:
        raise RuntimeError(f"{undated} calving records have no date. Delete them first (the importer can bring them "
                           "back from the dataset after an upgrade).")
    with op.batch_alter_table("calving_records") as batch:
        batch.drop_constraint("ck_calving_records_date_matches_basis", type_="check")
        batch.drop_constraint("ck_calving_records_date_basis", type_="check")
        batch.alter_column("calving_date", existing_type=sa.Date(), nullable=False)
        batch.drop_column("recorded_as")
        batch.drop_column("date_basis")
