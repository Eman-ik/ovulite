"""Field rules: the eligibility override, planned and cancelled transfers, the treatment cycle's outcome (demo critical
path step 11, DEC-107; SRS FR4.18, FR4.19, FR4.29, §3.12.3, §3.12.5, §3.12.6).

* ``et_transfers.eligibility_override_reason``: a transfer to a recipient whose latest evaluation said Not Recommended
  is saved only with the reason it went ahead (FR4.18).
* ``planned_transfers``: an embryo reserved for a recipient on a date. It ends Done (the transfer was saved) or
  Cancelled, with the reason and the embryo's fate: returned to stock, or discarded (FR4.19). An embryo, and a
  recipient, has at most one open plan (partial unique indexes: two people planning at once cannot both win, AT-24).
* ``synchronization_enrollments.outcome``: each cycle ends Transferred, Inseminated, Not transferred (with a reason)
  or Cancelled (with a reason) (FR4.29). The existing rows say what they record: a completed cycle with its transfer
  ended Transferred; one without, Not transferred; a withdrawn one, Cancelled, with its withdrawal reason. ``status``
  stays (Active, Completed, Withdrawn) and is held to the outcome.

Every conditional rule is a CASE: a CHECK passes when its expression is NULL (migration 034).

Revision ID: 035_field_rules
Revises: 034_order_progress
"""

import sqlalchemy as sa
from alembic import op

revision = "035_field_rules"
down_revision = "034_order_progress"
branch_labels = None
depends_on = None

OUTCOME_STATE = ("CASE WHEN outcome IS NULL THEN status = 'Active' WHEN outcome = 'Cancelled' THEN status = 'Withdrawn' "
                 "ELSE status = 'Completed' END")
OUTCOME_REASON = "CASE WHEN outcome IN ('Not transferred', 'Cancelled') THEN outcome_reason IS NOT NULL ELSE 1 = 1 END"
PLAN_CANCEL = ("CASE WHEN status = 'Cancelled' THEN cancel_reason IS NOT NULL AND embryo_fate IS NOT NULL "
               "ELSE cancel_reason IS NULL AND embryo_fate IS NULL END")
PLAN_DONE = "CASE WHEN status = 'Done' THEN transfer_id IS NOT NULL ELSE transfer_id IS NULL END"


def upgrade() -> None:
    with op.batch_alter_table("et_transfers") as batch:
        batch.add_column(sa.Column("eligibility_override_reason", sa.Text(), nullable=True))

    with op.batch_alter_table("synchronization_enrollments") as batch:
        batch.add_column(sa.Column("outcome", sa.String(20), nullable=True))
        batch.add_column(sa.Column("outcome_reason", sa.Text(), nullable=True))
        batch.add_column(sa.Column("ended_on", sa.Date(), nullable=True))
    op.execute("UPDATE synchronization_enrollments SET outcome = 'Transferred' "
               "WHERE status = 'Completed' AND transfer_id IS NOT NULL")
    op.execute("UPDATE synchronization_enrollments SET outcome = 'Not transferred', "
               "outcome_reason = 'Recorded as completed before cycle outcomes were kept' "
               "WHERE status = 'Completed' AND transfer_id IS NULL")
    op.execute("UPDATE synchronization_enrollments SET outcome = 'Cancelled', "
               "outcome_reason = COALESCE(withdrawn_reason, 'Recorded as withdrawn before cycle outcomes were kept') "
               "WHERE status = 'Withdrawn'")
    with op.batch_alter_table("synchronization_enrollments") as batch:
        batch.create_check_constraint(
            "ck_sync_enrollments_outcome",
            "outcome IS NULL OR outcome IN ('Transferred', 'Inseminated', 'Not transferred', 'Cancelled')")
        batch.create_check_constraint("ck_sync_enrollments_outcome_state", OUTCOME_STATE)
        batch.create_check_constraint("ck_sync_enrollments_outcome_reason", OUTCOME_REASON)

    op.create_table(
        "planned_transfers",
        sa.Column("planned_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("recipients.recipient_id"), nullable=False),
        sa.Column("embryo_id", sa.Integer(), sa.ForeignKey("embryos.embryo_id"), nullable=False),
        sa.Column("planned_date", sa.Date(), nullable=False),
        sa.Column("enrollment_id", sa.Integer(), sa.ForeignKey("synchronization_enrollments.enrollment_id")),
        sa.Column("status", sa.String(12), nullable=False, server_default="Planned"),
        sa.Column("cancel_reason", sa.Text()),
        sa.Column("embryo_fate", sa.String(20)),
        sa.Column("transfer_id", sa.Integer(), sa.ForeignKey("et_transfers.transfer_id")),
        sa.Column("notes", sa.Text()),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("ended_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("ended_at", sa.DateTime()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.CheckConstraint("status IN ('Planned', 'Done', 'Cancelled')", name="ck_planned_transfers_status"),
        sa.CheckConstraint("embryo_fate IS NULL OR embryo_fate IN ('Returned to stock', 'Discarded')",
                           name="ck_planned_transfers_fate"),
        sa.CheckConstraint(PLAN_CANCEL, name="ck_planned_transfers_cancel"),
        sa.CheckConstraint(PLAN_DONE, name="ck_planned_transfers_done"),
    )
    op.create_index("ix_planned_transfers_organization_id", "planned_transfers", ["organization_id"])
    op.create_index("ix_planned_transfers_recipient_id", "planned_transfers", ["recipient_id"])
    op.create_index("ix_planned_transfers_embryo_id", "planned_transfers", ["embryo_id"])
    op.create_index("uq_planned_transfers_embryo_open", "planned_transfers", ["embryo_id"], unique=True,
                    postgresql_where=sa.text("status = 'Planned'"), sqlite_where=sa.text("status = 'Planned'"))
    op.create_index("uq_planned_transfers_recipient_open", "planned_transfers", ["recipient_id"], unique=True,
                    postgresql_where=sa.text("status = 'Planned'"), sqlite_where=sa.text("status = 'Planned'"))


def downgrade() -> None:
    # Refused while a plan or a recorded outcome would be lost without a trace: the reason is the record.
    bind = op.get_bind()
    plans = bind.execute(sa.text("SELECT COUNT(*) FROM planned_transfers")).scalar()
    overrides = bind.execute(sa.text("SELECT COUNT(*) FROM et_transfers WHERE eligibility_override_reason IS NOT NULL")).scalar()
    outcomes = bind.execute(sa.text("SELECT COUNT(*) FROM synchronization_enrollments WHERE outcome IN "
                                    "('Inseminated', 'Not transferred') OR (outcome = 'Cancelled' AND "
                                    "outcome_reason IS DISTINCT FROM withdrawn_reason)")).scalar()
    if plans or overrides or outcomes:
        raise RuntimeError(f"Downgrade refused: {plans} planned transfers, {overrides} eligibility overrides and "
                           f"{outcomes} cycle outcomes would be lost. Export them first.")
    op.drop_index("uq_planned_transfers_recipient_open", table_name="planned_transfers")
    op.drop_index("uq_planned_transfers_embryo_open", table_name="planned_transfers")
    op.drop_index("ix_planned_transfers_embryo_id", table_name="planned_transfers")
    op.drop_index("ix_planned_transfers_recipient_id", table_name="planned_transfers")
    op.drop_index("ix_planned_transfers_organization_id", table_name="planned_transfers")
    op.drop_table("planned_transfers")
    with op.batch_alter_table("synchronization_enrollments") as batch:
        batch.drop_constraint("ck_sync_enrollments_outcome_reason", type_="check")
        batch.drop_constraint("ck_sync_enrollments_outcome_state", type_="check")
        batch.drop_constraint("ck_sync_enrollments_outcome", type_="check")
        batch.drop_column("ended_on")
        batch.drop_column("outcome_reason")
        batch.drop_column("outcome")
    with op.batch_alter_table("et_transfers") as batch:
        batch.drop_column("eligibility_override_reason")
