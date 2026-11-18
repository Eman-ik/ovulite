"""The grader's answer: an AI assessment holds a grade or, for option A, "poor" or "usable" (demo critical path step 14,
DEC-107; SRS FR6.5, FR6.8, FR6.9, OI-19).

The grader for the demo answers poor (grade 3) against usable (grades 1 and 2), not one of three grades, so its result
cannot be written as ``predicted_grade``. ``embryo_ai_assessments.answer`` holds it; ``predicted_grade`` may then be
empty. Every row has exactly one of the two (a CASE: a CHECK passes when its expression is NULL, migration 034). No
existing row changes: each has a grade and no answer.

Revision ID: 036_grader_answer
Revises: 035_field_rules
"""

import sqlalchemy as sa
from alembic import op

revision = "036_grader_answer"
down_revision = "035_field_rules"
branch_labels = None
depends_on = None

ONE_OF = "CASE WHEN answer IS NULL THEN predicted_grade IS NOT NULL ELSE predicted_grade IS NULL END"


def upgrade() -> None:
    with op.batch_alter_table("embryo_ai_assessments") as batch:
        batch.add_column(sa.Column("answer", sa.String(10), nullable=True))
        batch.alter_column("predicted_grade", existing_type=sa.Integer(), nullable=True)
        batch.create_check_constraint("ck_embryo_ai_answer", "answer IN ('poor', 'usable')")
        batch.create_check_constraint("ck_embryo_ai_grade_or_answer", ONE_OF)


def downgrade() -> None:
    # Refused while an answer would be lost: the column is the record of what the grader said.
    answers = op.get_bind().execute(sa.text("SELECT COUNT(*) FROM embryo_ai_assessments WHERE answer IS NOT NULL")).scalar()
    if answers:
        raise RuntimeError(f"Downgrade refused: {answers} poor-or-usable assessments would be lost. Export them first.")
    with op.batch_alter_table("embryo_ai_assessments") as batch:
        batch.drop_constraint("ck_embryo_ai_grade_or_answer", type_="check")
        batch.drop_constraint("ck_embryo_ai_answer", type_="check")
        batch.alter_column("predicted_grade", existing_type=sa.Integer(), nullable=False)
        batch.drop_column("answer")
