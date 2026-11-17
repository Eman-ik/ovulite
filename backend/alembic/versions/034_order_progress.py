"""Order progress (demo critical path step 6, DEC-107, DEC-108; SRS FR2.53 to FR2.58, REL-8).

Orders and their lines become records people edit through the API, so both get ``version`` (DEC-100: a save made
from an older version is refused with who changed the record and when).

An order's progress counts its delivered pregnancies "under the order's definition" (FR2.56), but the definition was
only text (``delivered_definition``, empty on all 20 imported orders; their terms say "pregnancies of 3 months").
Text cannot be counted. ``delivered_basis`` states it in a form the records can be checked against: pregnant at the
first check, at the second check, or at a check at least ``delivered_min_days`` days after the transfer or
insemination. With none set, delivered is not computed and the screen says so; nothing is assumed for old orders.

Revision ID: 034_order_progress
Revises: 033_follow_up_and_check_method
"""

import sqlalchemy as sa
from alembic import op

revision = "034_order_progress"
down_revision = "033_follow_up_and_check_method"
branch_labels = None
depends_on = None

MIN_DAYS_RULE = ("CASE WHEN delivered_basis = 'Days after' "
                 "THEN delivered_min_days IS NOT NULL AND delivered_min_days BETWEEN 1 AND 300 "
                 "ELSE delivered_min_days IS NULL END")


def upgrade() -> None:
    for table in ("client_orders", "client_order_lines"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    with op.batch_alter_table("client_orders") as batch:
        batch.add_column(sa.Column("delivered_basis", sa.String(20), nullable=True))
        batch.add_column(sa.Column("delivered_min_days", sa.Integer(), nullable=True))
        batch.create_check_constraint(
            "ck_client_orders_delivered_basis",
            "delivered_basis IS NULL OR delivered_basis IN ('First check', 'Second check', 'Days after')")
        # A CASE, not AND/OR: a CHECK passes when its expression is NULL, and "NULL BETWEEN 1 AND 300" is NULL, so the
        # plain form let "Days after" stand with no days (caught on a copy of the development database).
        batch.create_check_constraint("ck_client_orders_delivered_min_days", MIN_DAYS_RULE)


def downgrade() -> None:
    # The definitions set since are lost; the orders, their lines and links are untouched.
    with op.batch_alter_table("client_orders") as batch:
        batch.drop_constraint("ck_client_orders_delivered_min_days", type_="check")
        batch.drop_constraint("ck_client_orders_delivered_basis", type_="check")
        batch.drop_column("delivered_min_days")
        batch.drop_column("delivered_basis")
    for table in ("client_order_lines", "client_orders"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("version")
