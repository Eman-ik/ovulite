"""Clients, and the farms that belong to them (schema proposal change 4; approved by the owner on 14 November 2026,
DEC-94; SRS FR2.51).

There was no client table: the register's 35 clients (28 of them on 592 transfers) existed only as text in case
metadata, and the Clients page grouped transfers by the *customer* column, a different field with 3 values. A
``clients`` table, with a link from each transfer and from each farm a client owns. Names are not unique: six clients
may be another client under a different name and stay separate rows until the review answers are applied.

The rows themselves come from the importer, which reads clients.csv; a migration does not read dataset files.
Downgrade drops the links and the table; case metadata still holds the client as recorded.

Revision ID: 023_clients
Revises: 022_undated_outcomes
"""

import sqlalchemy as sa
from alembic import op

revision = "023_clients"
down_revision = "022_undated_outcomes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clients",
        sa.Column("client_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("code", sa.String(50)),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("also_recorded_as", sa.Text()),
        sa.Column("contact_name", sa.String(200)),
        sa.Column("contact_phone", sa.String(50)),
        sa.Column("contact_email", sa.String(200)),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "code", name="uq_clients_org_code"),
    )
    op.create_index("ix_clients_organization_id", "clients", ["organization_id"])
    for table in ("et_transfers", "laboratories"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("client_id", sa.Integer()))
            batch.create_foreign_key(f"fk_{table}_client_id", "clients", ["client_id"], ["client_id"])
            batch.create_index(f"ix_{table}_client_id", ["client_id"])


def downgrade() -> None:
    for table in ("laboratories", "et_transfers"):
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_client_id")
            batch.drop_constraint(f"fk_{table}_client_id", type_="foreignkey")
            batch.drop_column("client_id")
    op.drop_index("ix_clients_organization_id", table_name="clients")
    op.drop_table("clients")
