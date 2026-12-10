"""Starting an order (owner, 10 December 2026; DEC-173, the first hand-off of the order-driven flow).

An administrator starts a New order with the day its first work is planned (the OPU for embryo transfer, the
insemination for an insemination order) and, if chosen, the member of staff it is for. The order is In progress from
then on and its first work is on the worklist until a record serves it.

* client_orders.planned_start_on: the day the first work is planned.
* client_orders.assigned_to_id: the account it is for (optional).
* client_orders.started_at, started_by_id: when and by whom it was started.

Revision ID: 062_order_start
Revises: 061_order_spine
"""

import sqlalchemy as sa
from alembic import op

revision = "062_order_start"
down_revision = "061_order_spine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("client_orders") as batch:
        batch.add_column(sa.Column("planned_start_on", sa.Date()))
        batch.add_column(sa.Column("assigned_to_id", sa.Integer(),
                                   sa.ForeignKey("users.user_id", name="fk_client_orders_assigned_to")))
        batch.add_column(sa.Column("started_at", sa.DateTime()))
        batch.add_column(sa.Column("started_by_id", sa.Integer(),
                                   sa.ForeignKey("users.user_id", name="fk_client_orders_started_by")))


def downgrade() -> None:
    with op.batch_alter_table("client_orders") as batch:
        batch.drop_constraint("fk_client_orders_started_by", type_="foreignkey")
        batch.drop_constraint("fk_client_orders_assigned_to", type_="foreignkey")
        for name in ("started_by_id", "started_at", "assigned_to_id", "planned_start_on"):
            batch.drop_column(name)
