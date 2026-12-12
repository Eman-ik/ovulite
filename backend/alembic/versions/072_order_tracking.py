"""A client order's tracking ID, for the client to follow the order without signing in (DEC-191).

* client_orders.tracking_code: TRK-XXXX-XXXX-XXXX, twelve characters drawn at random from 31 letters and digits that
  cannot be misread (no 0, O, 1, I or L): about 59 bits, given by the server (app/services/order_tracking.py) on every
  new order and here to every order already recorded. Unique across the database: the public page finds the order by
  it alone. An administrator may replace it (the old one then finds nothing).

Revision ID: 072_order_tracking
Revises: 071_bell_marks
"""
import secrets

import sqlalchemy as sa
from alembic import op

revision = "072_order_tracking"
down_revision = "071_bell_marks"
branch_labels = None
depends_on = None

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # the service's own (order_tracking.ALPHABET); a migration keeps its copy


def _code() -> str:
    body = "".join(secrets.choice(ALPHABET) for _ in range(12))
    return f"TRK-{body[:4]}-{body[4:8]}-{body[8:]}"


def upgrade() -> None:
    op.add_column("client_orders", sa.Column("tracking_code", sa.String(20), nullable=True))
    bind = op.get_bind()
    orders = sa.table("client_orders", sa.column("order_id", sa.Integer), sa.column("tracking_code", sa.String))
    given: set[str] = set()
    for (order_id,) in bind.execute(sa.select(orders.c.order_id)).fetchall():
        code = _code()
        while code in given:
            code = _code()
        given.add(code)
        bind.execute(orders.update().where(orders.c.order_id == order_id).values(tracking_code=code))
    op.create_index("uq_client_orders_tracking_code", "client_orders", ["tracking_code"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_client_orders_tracking_code", table_name="client_orders")
    op.drop_column("client_orders", "tracking_code")
