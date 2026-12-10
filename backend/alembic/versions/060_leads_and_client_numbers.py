"""Leads from the public page and numbered client codes (owner, 10 December 2026; DEC-171).

* public_inquiries: what a visitor tells about their farm (farm, city, the animals they keep, the breed and the service
  they want, how many pregnancies) and the client an administrator made from the message (client_id).
* clients.source_code: the dataset's own id of a client (CL-AQ, CL-DAYZEE ...). The importer finds a client by it.
* clients.code: every client is numbered CL-1, CL-2 ... in the order they were made, the oldest first, and the code is
  never empty. The code a client had is kept in source_code.

Revision ID: 060_leads_and_client_numbers
Revises: 059_grade_1_to_3
"""

import sqlalchemy as sa
from alembic import op

revision = "060_leads_and_client_numbers"
down_revision = "059_grade_1_to_3"
branch_labels = None
depends_on = None

LEAD_COLUMNS = (
    sa.Column("farm", sa.String(120)),
    sa.Column("city", sa.String(80)),
    sa.Column("animals", sa.String(10)),
    sa.Column("animal_count", sa.Integer()),
    sa.Column("breed", sa.String(80)),
    sa.Column("service", sa.String(20)),
    sa.Column("pregnancies_wanted", sa.Integer()),
)


def upgrade() -> None:
    with op.batch_alter_table("public_inquiries") as batch:
        for column in LEAD_COLUMNS:
            batch.add_column(column)
        batch.add_column(sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.client_id", name="fk_public_inquiries_client"),
                                   nullable=True))
        batch.create_check_constraint("ck_public_inquiries_animals",
                                      "animals IS NULL OR animals IN ('Recipients', 'Donors', 'Both', 'None')")
        batch.create_check_constraint("ck_public_inquiries_service",
                                      "service IS NULL OR service IN ('Embryo transfer', 'IVF', 'Insemination', 'Not sure')")
        batch.create_check_constraint("ck_public_inquiries_counts",
                                      "(animal_count IS NULL OR animal_count BETWEEN 0 AND 100000) AND "
                                      "(pregnancies_wanted IS NULL OR pregnancies_wanted BETWEEN 1 AND 10000)")

    with op.batch_alter_table("clients") as batch:
        batch.add_column(sa.Column("source_code", sa.String(50)))
    bind = op.get_bind()
    bind.execute(sa.text("UPDATE clients SET source_code = code WHERE code IS NOT NULL AND TRIM(code) <> ''"))
    bind.execute(sa.text("UPDATE clients SET code = NULL"))  # the unique code may hold none while they are numbered
    rows = bind.execute(sa.text("SELECT client_id, organization_id FROM clients ORDER BY organization_id, created_at, client_id")).fetchall()
    number: dict[int, int] = {}
    for client_id, organization_id in rows:
        number[organization_id] = number.get(organization_id, 0) + 1
        bind.execute(sa.text("UPDATE clients SET code = :code WHERE client_id = :id"),
                     {"code": f"CL-{number[organization_id]}", "id": client_id})
    with op.batch_alter_table("clients") as batch:
        batch.alter_column("code", existing_type=sa.String(50), nullable=False)
        batch.create_unique_constraint("uq_clients_org_source_code", ["organization_id", "source_code"])


def downgrade() -> None:
    bind = op.get_bind()
    with op.batch_alter_table("clients") as batch:
        batch.drop_constraint("uq_clients_org_source_code", type_="unique")
        batch.alter_column("code", existing_type=sa.String(50), nullable=True)
    bind.execute(sa.text("UPDATE clients SET code = NULL"))
    bind.execute(sa.text("UPDATE clients SET code = source_code"))
    with op.batch_alter_table("clients") as batch:
        batch.drop_column("source_code")
    with op.batch_alter_table("public_inquiries") as batch:
        for name in ("ck_public_inquiries_counts", "ck_public_inquiries_service", "ck_public_inquiries_animals"):
            batch.drop_constraint(name, type_="check")
        batch.drop_constraint("fk_public_inquiries_client", type_="foreignkey")
        batch.drop_column("client_id")
        for column in reversed(LEAD_COLUMNS):
            batch.drop_column(column.name)
