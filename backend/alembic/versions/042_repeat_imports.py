"""A file already imported is imported again only when the user confirms it (SRS FR2.35; Phase 2 step 27).

The unique constraint on (organization, checksum) stopped every repeat with no way to confirm one. It becomes a partial
unique index on the open previews only (one preview per file, which a corrected mapping reuses), and a confirmed
repeat is a new batch whose `repeat_of` names the batch it repeats.

Revision ID: 042_repeat_imports
Revises: 041_configuration_snapshots
"""

import sqlalchemy as sa
from alembic import op

revision = "042_repeat_imports"
down_revision = "041_configuration_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("intake_batches") as batch:
        batch.drop_constraint("uq_intake_org_checksum", type_="unique")
        batch.add_column(sa.Column("repeat_of", sa.String(36), nullable=True))
        batch.create_foreign_key("fk_intake_batches_repeat_of", "intake_batches", ["repeat_of"], ["batch_id"])
    op.create_index("uq_intake_open_preview", "intake_batches", ["organization_id", "checksum"], unique=True,
                    postgresql_where=sa.text("status = 'preview'"), sqlite_where=sa.text("status = 'preview'"))
    op.create_index("ix_intake_org_checksum", "intake_batches", ["organization_id", "checksum"])


def downgrade() -> None:
    repeats = op.get_bind().execute(sa.text(
        "SELECT count(*) FROM (SELECT organization_id, checksum FROM intake_batches "
        "GROUP BY organization_id, checksum HAVING count(*) > 1) AS twice")).scalar()
    if repeats:
        raise RuntimeError(f"{repeats} file(s) were imported more than once with the user's confirmation; the old "
                           "unique constraint cannot hold them. Nothing was changed.")
    op.drop_index("ix_intake_org_checksum", table_name="intake_batches")
    op.drop_index("uq_intake_open_preview", table_name="intake_batches")
    with op.batch_alter_table("intake_batches") as batch:
        batch.drop_constraint("fk_intake_batches_repeat_of", type_="foreignkey")
        batch.drop_column("repeat_of")
        batch.create_unique_constraint("uq_intake_org_checksum", ["organization_id", "checksum"])
