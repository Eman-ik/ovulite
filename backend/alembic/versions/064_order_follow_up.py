"""An order's follow-up: a shortfall's remedy and the client told of discarded embryos (owner, 10 December 2026; DEC-176,
phase 4 part 2 of the order-driven flow).

* client_orders.shortfall_plan: how a shortfall is made up, chosen by an administrator: "Frozen embryos" (the order's
  frozen embryos are thawed and transferred) or "Another OPU" (a new round), with when and by whom it was chosen.
* client_orders.another_opu_on, another_opu_for_id: the new round's planned OPU day and the person it is for (optional).
* client_orders.leftover_told_on, leftover_told_by_id: when an administrator told the client that the embryos left over
  on an order without storage (storage 0) are discarded, and who.

Revision ID: 064_order_follow_up
Revises: 063_order_deliveries
"""

import sqlalchemy as sa
from alembic import op

revision = "064_order_follow_up"
down_revision = "063_order_deliveries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("client_orders") as batch:
        batch.add_column(sa.Column("shortfall_plan", sa.String(20)))
        batch.add_column(sa.Column("shortfall_planned_at", sa.DateTime()))
        batch.add_column(sa.Column("shortfall_planned_by_id", sa.Integer(),
                                   sa.ForeignKey("users.user_id", name="fk_client_orders_shortfall_by")))
        batch.add_column(sa.Column("another_opu_on", sa.Date()))
        batch.add_column(sa.Column("another_opu_for_id", sa.Integer(),
                                   sa.ForeignKey("users.user_id", name="fk_client_orders_another_opu_for")))
        batch.add_column(sa.Column("leftover_told_on", sa.Date()))
        batch.add_column(sa.Column("leftover_told_by_id", sa.Integer(),
                                   sa.ForeignKey("users.user_id", name="fk_client_orders_leftover_told_by")))
        batch.create_check_constraint(
            "ck_client_orders_shortfall_plan",
            "CASE WHEN shortfall_plan IS NULL THEN true "
            "WHEN shortfall_plan = 'Another OPU' THEN another_opu_on IS NOT NULL "
            "ELSE shortfall_plan = 'Frozen embryos' END")


def downgrade() -> None:
    with op.batch_alter_table("client_orders") as batch:
        batch.drop_constraint("ck_client_orders_shortfall_plan", type_="check")
        batch.drop_constraint("fk_client_orders_leftover_told_by", type_="foreignkey")
        batch.drop_constraint("fk_client_orders_another_opu_for", type_="foreignkey")
        batch.drop_constraint("fk_client_orders_shortfall_by", type_="foreignkey")
        for name in ("leftover_told_by_id", "leftover_told_on", "another_opu_for_id", "another_opu_on",
                     "shortfall_planned_by_id", "shortfall_planned_at", "shortfall_plan"):
            batch.drop_column(name)
