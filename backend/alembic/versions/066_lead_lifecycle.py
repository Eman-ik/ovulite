"""A visitor's lead has a life (owner, 12 December 2026; DEC-183, P1 phase 3).

* public_inquiries.status: New (not answered yet; the administrators' bell counts these), Contacted (answered, being
  followed), Client (made a client: set only by Make client, with its client), Declined (with its reason). The old
  states map as Open -> New, Handled with a client -> Client, Handled without -> Contacted.
* public_inquiries.decline_reason: why a lead was declined; required when it is Declined.
handled_by_user_id and handled_at now say who set the lead's state, and when; the audit trail keeps every change.

Revision ID: 066_lead_lifecycle
Revises: 065_order_closed
"""

import sqlalchemy as sa
from alembic import op

revision = "066_lead_lifecycle"
down_revision = "065_order_closed"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("public_inquiries") as batch:
        batch.drop_constraint("ck_public_inquiries_status", type_="check")
        batch.add_column(sa.Column("decline_reason", sa.Text()))
        batch.alter_column("status", existing_type=sa.String(10), server_default="New")
    op.execute("UPDATE public_inquiries SET status = CASE WHEN status = 'Open' THEN 'New' "
               "WHEN client_id IS NOT NULL THEN 'Client' ELSE 'Contacted' END")
    with op.batch_alter_table("public_inquiries") as batch:
        batch.create_check_constraint("ck_public_inquiries_status",
                                      "status IN ('New', 'Contacted', 'Client', 'Declined')")
        batch.create_check_constraint("ck_public_inquiries_declined", "status <> 'Declined' OR decline_reason IS NOT NULL")
        batch.create_check_constraint("ck_public_inquiries_client", "status <> 'Client' OR client_id IS NOT NULL")


def downgrade() -> None:
    with op.batch_alter_table("public_inquiries") as batch:
        batch.drop_constraint("ck_public_inquiries_client", type_="check")
        batch.drop_constraint("ck_public_inquiries_declined", type_="check")
        batch.drop_constraint("ck_public_inquiries_status", type_="check")
    op.execute("UPDATE public_inquiries SET status = CASE WHEN status = 'New' THEN 'Open' ELSE 'Handled' END")
    with op.batch_alter_table("public_inquiries") as batch:
        batch.alter_column("status", existing_type=sa.String(10), server_default="Open")
        batch.drop_column("decline_reason")
        batch.create_check_constraint("ck_public_inquiries_status", "status IN ('Open', 'Handled')")
