"""Embryo quality is graded 1 to 3 (SRS FR3.4, FR6.16, DR-3; DEC-155).

* Grade 1 good, 2 fair, 3 poor. A degenerated embryo is not graded: it is Discarded with that reason. The grade's limit is 3 on
  embryos, embryo_observations, embryo_thaws and embryo_ai_assessments (predicted_grade).
* A row that held the old fourth code keeps everything else: an embryo not discarded yet becomes Discarded, "Degenerated", and the code is
  emptied. The upgrade refuses where such an embryo was transferred: that record is corrected by a person first.

Revision ID: 059_grade_1_to_3
Revises: 058_evaluation_bcs
"""

import sqlalchemy as sa
from alembic import op

revision = "059_grade_1_to_3"
down_revision = "058_evaluation_bcs"
branch_labels = None
depends_on = None

CHECKS = (
    ("embryos", "ck_embryos_grade", "grade BETWEEN 1 AND {top}"),
    ("embryo_observations", "ck_embryo_observations_grade", "grade IS NULL OR grade BETWEEN 1 AND {top}"),
    ("embryo_thaws", "ck_embryo_thaws_grade", "grade IS NULL OR grade BETWEEN 1 AND {top}"),
    ("embryo_ai_assessments", "ck_embryo_ai_grade_range", "predicted_grade BETWEEN 1 AND {top}"),
)


def _limits(top: int) -> None:
    for table, name, rule in CHECKS:
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(name, type_="check")
            batch.create_check_constraint(name, rule.format(top=top))


def upgrade() -> None:
    bind = op.get_bind()
    moved = bind.execute(sa.text("SELECT COUNT(*) FROM embryos e WHERE e.grade > 3 AND (e.status = 'Transferred' OR EXISTS "
                                 "(SELECT 1 FROM et_transfers t WHERE t.embryo_id = e.embryo_id))")).scalar()
    read = bind.execute(sa.text("SELECT COUNT(*) FROM embryo_ai_assessments WHERE predicted_grade > 3")).scalar()
    if moved or read:
        raise RuntimeError(f"Upgrade refused: {moved} transferred embryo(s) and {read} assessment(s) hold a grade above 3. Correct them first; nothing is changed.")
    op.execute("UPDATE embryos SET status = 'Discarded', discarded_reason = COALESCE(NULLIF(TRIM(discarded_reason), ''), 'Degenerated'), grade = NULL WHERE grade > 3")
    op.execute("UPDATE embryo_observations SET grade = NULL, notes = CASE WHEN COALESCE(TRIM(notes), '') = '' THEN 'Degenerated' ELSE notes END WHERE grade > 3")
    op.execute("UPDATE embryo_thaws SET grade = NULL WHERE grade > 3")
    _limits(3)


def downgrade() -> None:
    _limits(4)
