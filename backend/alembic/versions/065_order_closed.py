"""An order that cannot reach its number is closed, partly delivered (owner, 12 December 2026; DEC-182, P1 phase 2).

* client_orders.status may be "Closed": ended by an administrator with fewer pregnancies delivered than ordered (the
  client accepts what was delivered), counted apart from Cancelled and from Completed. Closed returns to In progress
  only as a correction, with its reason, as Completed does.
* client_orders.close_reason: why it was closed; required when the order is Closed.

Revision ID: 065_order_closed
Revises: 064_order_follow_up
"""

import sqlalchemy as sa
from alembic import op

revision = "065_order_closed"
down_revision = "064_order_follow_up"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("client_orders") as batch:
        batch.add_column(sa.Column("close_reason", sa.Text()))
        batch.drop_constraint("ck_client_orders_status", type_="check")
        batch.create_check_constraint("ck_client_orders_status",
                                      "status IN ('New', 'In progress', 'Completed', 'Closed', 'Cancelled')")
        batch.create_check_constraint("ck_client_orders_close_reason",
                                      "status <> 'Closed' OR close_reason IS NOT NULL")


def downgrade() -> None:
    op.execute("UPDATE client_orders SET status = 'Completed' WHERE status = 'Closed'")
    with op.batch_alter_table("client_orders") as batch:
        batch.drop_constraint("ck_client_orders_close_reason", type_="check")
        batch.drop_constraint("ck_client_orders_status", type_="check")
        batch.create_check_constraint("ck_client_orders_status",
                                      "status IN ('New', 'In progress', 'Completed', 'Cancelled')")
        batch.drop_column("close_reason")
