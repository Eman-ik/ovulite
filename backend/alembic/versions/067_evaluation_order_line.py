"""A recipient is prepared for an order (owner, 12 December 2026; DEC-184, P1 phase 4).

* recipient_evaluations.order_line_id: the order line a recipient was evaluated for (optional; the imported evaluations
  have none). A planned transfer needs no column: its embryo's line is its order's.

Revision ID: 067_evaluation_order_line
Revises: 066_lead_lifecycle
"""

import sqlalchemy as sa
from alembic import op

revision = "067_evaluation_order_line"
down_revision = "066_lead_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("recipient_evaluations") as batch:
        batch.add_column(sa.Column("order_line_id", sa.Integer(),
                                   sa.ForeignKey("client_order_lines.line_id", name="fk_recipient_evaluations_order_line")))
        batch.create_index("ix_recipient_evaluations_order_line_id", ["order_line_id"])


def downgrade() -> None:
    with op.batch_alter_table("recipient_evaluations") as batch:
        batch.drop_index("ix_recipient_evaluations_order_line_id")
        batch.drop_constraint("fk_recipient_evaluations_order_line", type_="foreignkey")
        batch.drop_column("order_line_id")
