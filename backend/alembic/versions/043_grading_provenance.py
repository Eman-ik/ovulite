"""Every grading result keeps its model version, its image, the user and the time (SRS FR6.9; Phase 2 step 28).

`embryo_ai_assessments.image_id` points at the stored copy of the image (`embryo_images`), beside the SHA-256 of the
bytes the model measured. `ck_embryo_ai_provenance` refuses a row without the image (both), the user or the time.
Rows recorded before cannot have the stored copy: on a table that already holds rows the rule is added NOT VALID,
so it holds for every new row and the old ones stay as they were recorded (none on the development database).

Revision ID: 043_grading_provenance
Revises: 042_repeat_imports
"""

import sqlalchemy as sa
from alembic import op

revision = "043_grading_provenance"
down_revision = "042_repeat_imports"
branch_labels = None
depends_on = None

RULE = ("image_sha256 IS NOT NULL AND image_id IS NOT NULL AND assessed_by_user_id IS NOT NULL "
        "AND assessed_at IS NOT NULL")


def upgrade() -> None:
    op.add_column("embryo_ai_assessments", sa.Column("image_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_embryo_ai_image", "embryo_ai_assessments", "embryo_images", ["image_id"], ["image_id"])
    held = op.get_bind().execute(sa.text("SELECT count(*) FROM embryo_ai_assessments")).scalar()
    if held:
        op.execute(f"ALTER TABLE embryo_ai_assessments ADD CONSTRAINT ck_embryo_ai_provenance CHECK ({RULE}) NOT VALID")
        print(f"043: {held} earlier grading result(s) kept as recorded; the rule holds for new ones.")
    else:
        op.create_check_constraint("ck_embryo_ai_provenance", "embryo_ai_assessments", RULE)


def downgrade() -> None:
    linked = op.get_bind().execute(sa.text(
        "SELECT count(*) FROM embryo_ai_assessments WHERE image_id IS NOT NULL")).scalar()
    if linked:
        raise RuntimeError(f"{linked} grading result(s) name their stored image; going below 043 would lose that "
                           "link (SRS FR6.9). Nothing was changed.")
    op.drop_constraint("ck_embryo_ai_provenance", "embryo_ai_assessments", type_="check")
    op.drop_constraint("fk_embryo_ai_image", "embryo_ai_assessments", type_="foreignkey")
    op.drop_column("embryo_ai_assessments", "image_id")
