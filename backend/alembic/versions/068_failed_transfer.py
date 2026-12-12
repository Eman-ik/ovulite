"""A transfer that failed: the embryo was not deposited or was lost during the transfer (the review's N6, DEC-186).

* et_transfers.follow_up_lost_reason may be 'Failed': the transfer takes no check, is left out of every pregnancy rate
  and counted on its own, like a recipient lost to follow-up (FR4.20), and on its order it is a failed record, which the
  shortfall counts.

Revision ID: 068_failed_transfer
Revises: 067_evaluation_order_line
"""

from alembic import op

revision = "068_failed_transfer"
down_revision = "067_evaluation_order_line"
branch_labels = None
depends_on = None

OLD = "follow_up_lost_reason IN ('Sold', 'Died', 'Moved', 'Other')"
NEW = "follow_up_lost_reason IN ('Sold', 'Died', 'Moved', 'Other', 'Failed')"


def upgrade() -> None:
    op.drop_constraint("ck_et_transfers_follow_up_reason", "et_transfers", type_="check")
    op.create_check_constraint("ck_et_transfers_follow_up_reason", "et_transfers", NEW)


def downgrade() -> None:
    # The older release knows no failed transfer: it reads one as lost to follow-up for another reason, said in the note.
    op.execute("UPDATE et_transfers SET follow_up_lost_reason = 'Other', follow_up_lost_note = "
               "'Transfer failed: embryo not deposited.' || COALESCE(' ' || follow_up_lost_note, '') "
               "WHERE follow_up_lost_reason = 'Failed'")
    op.drop_constraint("ck_et_transfers_follow_up_reason", "et_transfers", type_="check")
    op.create_check_constraint("ck_et_transfers_follow_up_reason", "et_transfers", OLD)
