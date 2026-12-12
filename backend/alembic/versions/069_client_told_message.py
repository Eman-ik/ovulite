"""What the client was told about left-over embryos, and how (the review's item 16, DEC-187).

* client_orders.leftover_told_way: WhatsApp, Email, Phone call or In person.
* client_orders.leftover_told_text: the words sent, as the administrator sent them. Until now only the day and who
  were kept. An earlier telling's words stay in the audit trail's before and after values.

Revision ID: 069_client_told_message
Revises: 068_failed_transfer
"""

import sqlalchemy as sa
from alembic import op

revision = "069_client_told_message"
down_revision = "068_failed_transfer"
branch_labels = None
depends_on = None

WAYS = "leftover_told_way IS NULL OR leftover_told_way IN ('WhatsApp', 'Email', 'Phone call', 'In person')"


def upgrade() -> None:
    op.add_column("client_orders", sa.Column("leftover_told_way", sa.String(20), nullable=True))
    op.add_column("client_orders", sa.Column("leftover_told_text", sa.Text(), nullable=True))
    op.create_check_constraint("ck_client_orders_leftover_told_way", "client_orders", WAYS)


def downgrade() -> None:
    op.drop_constraint("ck_client_orders_leftover_told_way", "client_orders", type_="check")
    op.drop_column("client_orders", "leftover_told_text")
    op.drop_column("client_orders", "leftover_told_way")
