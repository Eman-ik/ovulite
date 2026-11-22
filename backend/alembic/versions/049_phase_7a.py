"""Phase 7a: twins at calving (SRS FR4.26; DEC-138).

A calving said "single or twins" only in its notes. `calving_records.calf_count` is 1 or 2 (empty when not recorded,
as every earlier record is), and a second calf's sex, outcome (live or stillborn) and birth weight have their own
columns, filled only for twins. The first calf keeps `outcome`, `calf_sex`, `calf_weight_kg` and `assisted` (a
difficult birth). An abortion stays a pregnancy loss, the outcome `Abortion`, with no calves.

Revision ID: 049_phase_7a
Revises: 048_phase_4f
"""

import sqlalchemy as sa
from alembic import op

revision = "049_phase_7a"
down_revision = "048_phase_4f"
branch_labels = None
depends_on = None

T = "calving_records"


def upgrade() -> None:
    op.add_column(T, sa.Column("calf_count", sa.SmallInteger()))
    op.add_column(T, sa.Column("second_calf_sex", sa.String(10)))
    op.add_column(T, sa.Column("second_calf_outcome", sa.String(20)))
    op.add_column(T, sa.Column("second_calf_weight_kg", sa.Numeric(5, 2)))
    op.create_check_constraint("ck_calving_records_calf_count", T, "calf_count IN (1, 2)")
    op.create_check_constraint("ck_calving_records_second_calf_sex", T,
                               "second_calf_sex IN ('Male', 'Female', 'Unknown')")
    op.create_check_constraint("ck_calving_records_second_calf_outcome", T,
                               "second_calf_outcome IN ('Live Birth', 'Stillbirth')")
    # A CHECK passes on NULL, so the rule is a CASE: a second calf only with twins.
    op.create_check_constraint(
        "ck_calving_records_second_calf_twins", T,
        "CASE WHEN calf_count = 2 THEN TRUE ELSE second_calf_sex IS NULL AND second_calf_outcome IS NULL "
        "AND second_calf_weight_kg IS NULL END")


def downgrade() -> None:
    for name in ("second_calf_twins", "second_calf_outcome", "second_calf_sex", "calf_count"):
        op.drop_constraint(f"ck_calving_records_{name}", T, type_="check")
    for column in ("second_calf_weight_kg", "second_calf_outcome", "second_calf_sex", "calf_count"):
        op.drop_column(T, column)
