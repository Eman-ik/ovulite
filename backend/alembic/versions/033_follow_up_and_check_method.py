"""Lost to follow-up, and the pregnancy check's method (PLAN step 3.2; the owner's go-ahead, "go ahead to each", on 16
November 2026, DEC-105; SRS FR4.20, FR4.23, FR7.23).

A transfer whose recipient could not be checked (sold, died, moved) had nowhere to be recorded: it stayed "awaiting a
result" forever. ``et_transfers`` gains when it was found lost to follow-up, the reason, a note and who recorded it.
A check's method allowed "Blood Test" and "Other"; the SRS names ultrasound, rectal palpation, or a blood test (PAG or
P4). No check in the development database records a method, so no row changes; the upgrade refuses if one would.

Revision ID: 033_follow_up_and_check_method
Revises: 032_review_flags
"""

import sqlalchemy as sa
from alembic import op

revision = "033_follow_up_and_check_method"
down_revision = "032_review_flags"
branch_labels = None
depends_on = None

FOLLOW_UP = ("follow_up_lost_on", "follow_up_lost_reason", "follow_up_lost_note", "follow_up_lost_by_user_id")
OLD_METHODS = "method IN ('Ultrasound', 'Rectal Palpation', 'Blood Test', 'Other')"
NEW_METHODS = "method IN ('Ultrasound', 'Rectal Palpation', 'Blood Test (PAG)', 'Blood Test (P4)')"


def upgrade() -> None:
    bind = op.get_bind()
    old = bind.execute(sa.text("SELECT count(*) FROM pregnancy_checks WHERE method IN ('Blood Test', 'Other')")).scalar()
    if old:
        raise RuntimeError(f"{old} pregnancy checks record the method 'Blood Test' or 'Other'; say which blood test (PAG "
                           "or P4), or which method, before upgrading.")
    with op.batch_alter_table("et_transfers") as batch:
        batch.add_column(sa.Column("follow_up_lost_on", sa.Date()))
        batch.add_column(sa.Column("follow_up_lost_reason", sa.String(10)))
        batch.add_column(sa.Column("follow_up_lost_note", sa.Text()))
        batch.add_column(sa.Column("follow_up_lost_by_user_id", sa.Integer()))
        batch.create_foreign_key("fk_et_transfers_follow_up_lost_by_user_id", "users", ["follow_up_lost_by_user_id"],
                                 ["user_id"])
        batch.create_check_constraint("ck_et_transfers_follow_up_reason",
                                      "follow_up_lost_reason IN ('Sold', 'Died', 'Moved', 'Other')")
        batch.create_check_constraint("ck_et_transfers_follow_up_both",
                                      "(follow_up_lost_on IS NULL) = (follow_up_lost_reason IS NULL)")
    with op.batch_alter_table("pregnancy_checks") as batch:
        batch.drop_constraint("ck_pregnancy_checks_method", type_="check")
        batch.create_check_constraint("ck_pregnancy_checks_method", NEW_METHODS)


def downgrade() -> None:
    bind = op.get_bind()
    lost = bind.execute(sa.text("SELECT count(*) FROM et_transfers WHERE follow_up_lost_on IS NOT NULL")).scalar()
    blood = bind.execute(sa.text("SELECT count(*) FROM pregnancy_checks WHERE method LIKE 'Blood Test (%'")).scalar()
    if lost or blood:
        raise RuntimeError(f"{lost} transfers recorded as lost to follow-up and {blood} checks by PAG or P4 are kept. "
                           "Downgrading would lose that; deal with them first.")
    with op.batch_alter_table("pregnancy_checks") as batch:
        batch.drop_constraint("ck_pregnancy_checks_method", type_="check")
        batch.create_check_constraint("ck_pregnancy_checks_method", OLD_METHODS)
    with op.batch_alter_table("et_transfers") as batch:
        batch.drop_constraint("ck_et_transfers_follow_up_both", type_="check")
        batch.drop_constraint("ck_et_transfers_follow_up_reason", type_="check")
        batch.drop_constraint("fk_et_transfers_follow_up_lost_by_user_id", type_="foreignkey")
        for column in reversed(FOLLOW_UP):
            batch.drop_column(column)
