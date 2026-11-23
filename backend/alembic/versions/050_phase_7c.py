"""Phase 7c: one animal in two roles, re-tags, semen sources, released embryos, bank stock counts (DEC-140).

* SRS FR2.28: `recipients.donor_id` says the recipient is the same animal as a donor (one link per animal).
* SRS FR2.29: `previous_tags.new_tag`, the tag that replaced the one kept (empty on rows kept before).
* SRS FR2.32: `sires.record_kind` ('Animal' or 'Semen source') and `straw_batch`; a semen source names its stud or
  supplier.
* SRS FR3.15: the embryo status Released, with `released_on` and `released_to` (its destination).
* SRS FR3.22: `bank_stock_counts`, a physical count of straws in a tank (or one canister of it), with the number the
  records held there when it was counted.

Revision ID: 050_phase_7c
Revises: 049_phase_7a
"""

import sqlalchemy as sa
from alembic import op

revision = "050_phase_7c"
down_revision = "049_phase_7a"
branch_labels = None
depends_on = None

OLD_STATUSES = "('In Culture', 'Transferable', 'Frozen', 'Thawed', 'Assigned', 'Transferred', 'Discarded')"
NEW_STATUSES = "('In Culture', 'Transferable', 'Frozen', 'Thawed', 'Assigned', 'Transferred', 'Discarded', 'Released')"


def upgrade() -> None:
    op.add_column("recipients", sa.Column("donor_id", sa.Integer(), sa.ForeignKey("donors.donor_id")))
    op.create_index("uq_recipients_donor_id", "recipients", ["donor_id"], unique=True,
                    postgresql_where=sa.text("donor_id IS NOT NULL"))
    op.add_column("previous_tags", sa.Column("new_tag", sa.String(50)))
    op.add_column("sires", sa.Column("record_kind", sa.String(20), nullable=False, server_default="Animal"))
    op.add_column("sires", sa.Column("straw_batch", sa.String(100)))
    op.create_check_constraint("ck_sires_record_kind", "sires", "record_kind IN ('Animal', 'Semen source')")
    op.create_check_constraint("ck_sires_semen_source_supplier", "sires",
                               "CASE WHEN record_kind = 'Semen source' THEN semen_supplier IS NOT NULL ELSE TRUE END")
    op.add_column("embryos", sa.Column("released_on", sa.Date()))
    op.add_column("embryos", sa.Column("released_to", sa.Text()))
    op.drop_constraint("ck_embryos_status", "embryos", type_="check")
    op.create_check_constraint("ck_embryos_status", "embryos", f"status IS NULL OR status IN {NEW_STATUSES}")
    op.create_check_constraint("ck_embryos_released", "embryos",
                               "CASE WHEN status = 'Released' THEN released_on IS NOT NULL AND released_to IS NOT NULL "
                               "ELSE TRUE END")
    op.create_table(
        "bank_stock_counts",
        sa.Column("count_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False,
                  index=True),
        sa.Column("tank", sa.String(40), nullable=False),
        sa.Column("canister", sa.String(40)),
        sa.Column("counted_on", sa.Date(), nullable=False),
        sa.Column("straws_counted", sa.Integer(), nullable=False),
        sa.Column("straws_recorded", sa.Integer(), nullable=False),
        sa.Column("recorded_embryo_ids", sa.JSON(), nullable=False),
        sa.Column("counted_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("straws_counted >= 0 AND straws_recorded >= 0", name="ck_bank_stock_counts_numbers"),
    )


def downgrade() -> None:
    op.drop_table("bank_stock_counts")
    op.drop_constraint("ck_embryos_released", "embryos", type_="check")
    op.drop_constraint("ck_embryos_status", "embryos", type_="check")
    op.create_check_constraint("ck_embryos_status", "embryos", f"status IS NULL OR status IN {OLD_STATUSES}")
    op.drop_column("embryos", "released_to")
    op.drop_column("embryos", "released_on")
    op.drop_constraint("ck_sires_semen_source_supplier", "sires", type_="check")
    op.drop_constraint("ck_sires_record_kind", "sires", type_="check")
    op.drop_column("sires", "straw_batch")
    op.drop_column("sires", "record_kind")
    op.drop_column("previous_tags", "new_tag")
    op.drop_index("uq_recipients_donor_id", table_name="recipients")
    op.drop_column("recipients", "donor_id")
