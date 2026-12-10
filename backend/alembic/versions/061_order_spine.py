"""The order's spine (owner, 10 December 2026; DEC-172, phase 2 of the order-driven flow).

* client_orders.storage_months replaces storage_years: 0 means the order's embryos are not frozen, else 6 to 36 months.
  A stored number of years becomes months (2 years: 24); one that would be above 36 months stops the migration.
* client_orders.donor_breed, sire_breed, recipient_breed: the breed the order asks for, from the breed list.
* controlled_list_items: a third list, breed, filled from the breeds the donors, recipients and sires already carry;
  added_for_order_id names the order whose form added a breed (the client brought it).
* opu_sessions.order_line_id and ivf_batches.order_line_id: the order line the laboratory's work serves (optional;
  the imported records have none).
* An order saved with no code is given the next CO-<year>-<nn> of its organization, in the year of its order date (of
  its making when it has none), the oldest first; the downgrade leaves the codes given.

Revision ID: 061_order_spine
Revises: 060_leads_and_client_numbers
"""

import sqlalchemy as sa
from alembic import op

revision = "061_order_spine"
down_revision = "060_leads_and_client_numbers"
branch_labels = None
depends_on = None

BREEDS = ("donor_breed", "sire_breed", "recipient_breed")
LAB = ("opu_sessions", "ivf_batches")


def upgrade() -> None:
    bind = op.get_bind()
    too_long = bind.execute(sa.text("SELECT count(*) FROM client_orders WHERE storage_years > 3")).scalar()
    if too_long:
        raise RuntimeError(f"{too_long} order(s) store embryos for more than 3 years; storage is now 0 or 6 to 36 "
                           "months. Correct them first. Nothing was changed.")
    with op.batch_alter_table("client_orders") as batch:
        batch.add_column(sa.Column("storage_months", sa.SmallInteger()))
        for name in BREEDS:
            batch.add_column(sa.Column(name, sa.String(100)))
    bind.execute(sa.text("UPDATE client_orders SET storage_months = storage_years * 12 WHERE storage_years IS NOT NULL"))
    with op.batch_alter_table("client_orders") as batch:
        batch.drop_constraint("ck_client_orders_storage_years", type_="check")
        batch.drop_column("storage_years")
        batch.create_check_constraint("ck_client_orders_storage_months",
                                      "storage_months IS NULL OR storage_months = 0 OR storage_months BETWEEN 6 AND 36")

    with op.batch_alter_table("controlled_list_items") as batch:
        batch.drop_constraint("ck_controlled_list_name", type_="check")
        batch.create_check_constraint("ck_controlled_list_name",
                                      "list_name IN ('culture_medium', 'semen_supplier', 'breed')")
        batch.add_column(sa.Column("added_for_order_id", sa.Integer(),
                                   sa.ForeignKey("client_orders.order_id", name="fk_controlled_list_items_order",
                                                 ondelete="SET NULL")))
    bind.execute(sa.text("""
        INSERT INTO controlled_list_items (organization_id, list_name, name)
        SELECT DISTINCT ON (organization_id, lower(trim(v))) organization_id, 'breed', trim(v) FROM (
            SELECT organization_id, breed AS v FROM donors
            UNION ALL SELECT organization_id, breed FROM recipients
            UNION ALL SELECT organization_id, breed FROM sires) AS breeds
        WHERE v IS NOT NULL AND trim(v) <> ''
        ORDER BY organization_id, lower(trim(v)), trim(v)
    """))

    rows = bind.execute(sa.text("SELECT order_id, organization_id, order_date, created_at FROM client_orders "
                                "WHERE code IS NULL OR trim(code) = '' ORDER BY created_at, order_id")).fetchall()
    for order_id, organization_id, order_date, created_at in rows:
        year = (order_date or created_at).year
        taken = bind.execute(sa.text("SELECT code FROM client_orders WHERE organization_id = :org AND code LIKE :like"),
                             {"org": organization_id, "like": f"CO-{year}-%"}).scalars().all()
        numbers = [int(c.rsplit("-", 1)[1]) for c in taken if c.rsplit("-", 1)[1].isdigit() and c.count("-") == 2]
        bind.execute(sa.text("UPDATE client_orders SET code = :code WHERE order_id = :id"),
                     {"code": f"CO-{year}-{max(numbers, default=0) + 1:02d}", "id": order_id})

    for table in LAB:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("order_line_id", sa.Integer(),
                                       sa.ForeignKey("client_order_lines.line_id", name=f"fk_{table}_order_line")))
            batch.create_index(f"ix_{table}_order_line_id", ["order_line_id"])


def downgrade() -> None:
    bind = op.get_bind()
    for table in LAB:
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_order_line_id")
            batch.drop_constraint(f"fk_{table}_order_line", type_="foreignkey")
            batch.drop_column("order_line_id")
    bind.execute(sa.text("DELETE FROM controlled_list_items WHERE list_name = 'breed'"))
    with op.batch_alter_table("controlled_list_items") as batch:
        batch.drop_constraint("fk_controlled_list_items_order", type_="foreignkey")
        batch.drop_column("added_for_order_id")
        batch.drop_constraint("ck_controlled_list_name", type_="check")
        batch.create_check_constraint("ck_controlled_list_name", "list_name IN ('culture_medium', 'semen_supplier')")

    odd = bind.execute(sa.text("SELECT count(*) FROM client_orders WHERE storage_months IS NOT NULL "
                               "AND (storage_months = 0 OR storage_months % 12 <> 0)")).scalar()
    if odd:
        raise RuntimeError(f"{odd} order(s) store embryos for a time that is not whole years (or not at all); "
                           "below 061 storage is in years. Nothing was changed.")
    with op.batch_alter_table("client_orders") as batch:
        batch.add_column(sa.Column("storage_years", sa.SmallInteger()))
    bind.execute(sa.text("UPDATE client_orders SET storage_years = storage_months / 12 WHERE storage_months IS NOT NULL"))
    with op.batch_alter_table("client_orders") as batch:
        batch.drop_constraint("ck_client_orders_storage_months", type_="check")
        for name in reversed(BREEDS):
            batch.drop_column(name)
        batch.drop_column("storage_months")
        batch.create_check_constraint("ck_client_orders_storage_years",
                                      "storage_years IS NULL OR storage_years BETWEEN 1 AND 30")
