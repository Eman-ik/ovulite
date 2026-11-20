"""Natural heat as a protocol type, the observed estrus date, and insemination steps that follow a template
(SRS FR4.10, FR4.27, FR4.33; Phase 1 step 22).

- `protocols.protocol_type`: Synchronization (the default) or Natural heat, a protocol with no hormone steps. The two
  imported protocols named "Natural heat" and "Natural" (16 and 11 transfers, no steps) become Natural heat; the second
  is read so because it has no steps and its transfers name no hormone (DEC-122, for the vet team to confirm).
- `et_transfers.estrus_date`: the observed estrus date, which a new transfer on natural heat must record (FR4.27).
  Imported transfers keep what the register wrote (their heat day); no date is computed for them.
- `insemination_treatments.protocol_step_id`: the template step an insemination treatment carries out (FR4.33).

Revision ID: 039_natural_heat
Revises: 038_animal_status
"""

import sqlalchemy as sa
from alembic import op

revision = "039_natural_heat"
down_revision = "038_animal_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("protocols") as batch:
        batch.add_column(sa.Column("protocol_type", sa.String(20), nullable=False, server_default="Synchronization"))
        batch.create_check_constraint("ck_protocols_type", "protocol_type IN ('Synchronization', 'Natural heat')")
    op.execute("UPDATE protocols SET protocol_type = 'Natural heat' WHERE lower(name) IN ('natural heat', 'natural') "
               "AND NOT EXISTS (SELECT 1 FROM protocol_steps s WHERE s.protocol_id = protocols.protocol_id)")
    with op.batch_alter_table("et_transfers") as batch:
        batch.add_column(sa.Column("estrus_date", sa.Date(), nullable=True))
    with op.batch_alter_table("insemination_treatments") as batch:
        batch.add_column(sa.Column("protocol_step_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_insemination_treatments_protocol_step", "protocol_steps", ["protocol_step_id"],
                                 ["step_id"])


def downgrade() -> None:
    with op.batch_alter_table("insemination_treatments") as batch:
        batch.drop_constraint("fk_insemination_treatments_protocol_step", type_="foreignkey")
        batch.drop_column("protocol_step_id")
    with op.batch_alter_table("et_transfers") as batch:
        batch.drop_column("estrus_date")
    with op.batch_alter_table("protocols") as batch:
        batch.drop_constraint("ck_protocols_type", type_="check")
        batch.drop_column("protocol_type")
