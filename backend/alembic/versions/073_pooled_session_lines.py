"""A pooled OPU session serves an order line per donor (the end-to-end review's #16, DEC-206).

* opu_session_donors.order_line_id: the client order line this donor's oocytes serve, when it is not the session's own
  (opu_sessions.order_line_id). Two clients' cows collected together then serve both orders, and the second order no
  longer waits for an OPU already done. Empty on every row recorded before: those serve the session's line, as before.

Revision ID: 073_pooled_session_lines
Revises: 072_order_tracking
"""
import sqlalchemy as sa
from alembic import op

revision = "073_pooled_session_lines"
down_revision = "072_order_tracking"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("opu_session_donors", sa.Column(
        "order_line_id", sa.Integer,
        sa.ForeignKey("client_order_lines.line_id", name="fk_opu_session_donors_order_line"), nullable=True))
    op.create_index("ix_opu_session_donors_order_line", "opu_session_donors", ["order_line_id"])


def downgrade() -> None:
    op.drop_index("ix_opu_session_donors_order_line", table_name="opu_session_donors")
    op.drop_constraint("fk_opu_session_donors_order_line", "opu_session_donors", type_="foreignkey")
    op.drop_column("opu_session_donors", "order_line_id")
