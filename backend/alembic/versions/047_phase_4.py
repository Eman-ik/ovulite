"""Phase 4c to 4e: orders, laboratory, veterinary work and AI records (DEC-132).

Orders (4c):
* FR2.54: an order line's semen has its sorted sex (DR-7): Female or Male for sexed semen, Not sorted for
  conventional; empty where the sheet did not say (none of the 379 imported lines says it).
* FR3.18: an order may set how many years its client's embryos are stored (`storage_years`), entered by an
  administrator from the order's terms (free text); a client-owned embryo's storage end is its freezing date plus that,
  or the default (2 years, Appendix F).

Laboratory and veterinary work (4d):
* FR3.3, FR4.31: an IVF batch's and an insemination's semen have their sorted sex, by the same rule. None imported
  says it, so all start empty.
* FR3.5: an embryo's origin. "IVF" is made here and needs its IVF batch (BR3.5: stages are not skipped); "MOET" and
  "Brought in" came from elsewhere and have none. Embryos with an IVF batch are IVF; the others (all 931 imported,
  none of which names its batch) keep no origin: not recorded, never guessed.
* FR4.3: a transfer's side, location, difficulty and notes (none imported).
* FR4.32: `insemination_calvings`, an insemination's calving or loss, by the rules a transfer's follows: one per cycle,
  dated or recorded as written with no date, never estimated.

AI records (4e):
* AIG-5: each prediction keeps the SHA-256 of the model file that made it, beside its version and its inputs
  (`feature_snapshot`). Earlier predictions have none: the file that made them cannot be named now.

Revision ID: 047_phase_4
Revises: 046_phase_4b
"""

import sqlalchemy as sa
from alembic import op

revision = "047_phase_4"
down_revision = "046_phase_4b"
branch_labels = None
depends_on = None

SORTED_SEX_VALUES = "sorted_sex IS NULL OR sorted_sex IN ('Female', 'Male', 'Not sorted')"
# A conditional rule is a CASE (a CHECK passes on NULL): Female or Male only for sexed semen, Not sorted only for
# conventional semen.
SORTED_SEX_MATCHES = ("CASE WHEN sorted_sex IN ('Female', 'Male') THEN semen_type = 'Sexed' "
                      "WHEN sorted_sex = 'Not sorted' THEN semen_type = 'Conventional' ELSE true END")
SORTED_SEX_TABLES = ("client_order_lines", "ivf_batches", "insemination_cycles")


def upgrade() -> None:
    bind = op.get_bind()
    for table in SORTED_SEX_TABLES:
        op.add_column(table, sa.Column("sorted_sex", sa.String(12), nullable=True))
        op.create_check_constraint(f"ck_{table}_sorted_sex", table, SORTED_SEX_VALUES)
        op.create_check_constraint(f"ck_{table}_sorted_sex_semen", table, SORTED_SEX_MATCHES)
    op.add_column("client_orders", sa.Column("storage_years", sa.SmallInteger(), nullable=True))
    op.create_check_constraint("ck_client_orders_storage_years", "client_orders",
                               "storage_years IS NULL OR storage_years BETWEEN 1 AND 30")

    op.add_column("embryos", sa.Column("origin", sa.String(20), nullable=True))
    op.add_column("embryos", sa.Column("origin_note", sa.Text(), nullable=True))
    bind.execute(sa.text("UPDATE embryos SET origin = 'IVF' WHERE ivf_batch_id IS NOT NULL"))
    op.create_check_constraint("ck_embryos_origin", "embryos",
                               "origin IS NULL OR origin IN ('IVF', 'MOET', 'Brought in')")
    op.create_check_constraint("ck_embryos_origin_batch", "embryos",
                               "CASE WHEN origin = 'IVF' THEN ivf_batch_id IS NOT NULL "
                               "WHEN origin IN ('MOET', 'Brought in') THEN ivf_batch_id IS NULL ELSE true END")

    op.add_column("et_transfers", sa.Column("transfer_side", sa.String(10), nullable=True))
    op.add_column("et_transfers", sa.Column("transfer_location", sa.String(100), nullable=True))
    op.add_column("et_transfers", sa.Column("transfer_difficulty", sa.String(100), nullable=True))
    op.add_column("et_transfers", sa.Column("notes", sa.Text(), nullable=True))
    op.create_check_constraint("ck_et_transfers_transfer_side", "et_transfers",
                               "transfer_side IS NULL OR transfer_side IN ('Left', 'Right')")

    op.create_table(
        "insemination_calvings",
        sa.Column("calving_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False,
                  index=True),
        sa.Column("cycle_id", sa.Integer(), sa.ForeignKey("insemination_cycles.cycle_id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("calving_date", sa.Date(), nullable=True),
        sa.Column("date_basis", sa.String(20), nullable=False, server_default="recorded"),
        sa.Column("recorded_as", sa.String(200), nullable=True),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("calf_sex", sa.String(10), nullable=True),
        sa.Column("gestation_days", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("recorded_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("cycle_id", name="uq_insemination_calvings_cycle"),
        sa.CheckConstraint("outcome IN ('Live Birth', 'Stillbirth', 'Abortion')", name="ck_insemination_calvings_outcome"),
        sa.CheckConstraint("calf_sex IS NULL OR calf_sex IN ('Male', 'Female', 'Unknown')",
                           name="ck_insemination_calvings_calf_sex"),
        sa.CheckConstraint("date_basis IN ('recorded', 'not_recorded')", name="ck_insemination_calvings_date_basis"),
        sa.CheckConstraint("CASE WHEN date_basis = 'recorded' THEN calving_date IS NOT NULL "
                           "ELSE calving_date IS NULL AND recorded_as IS NOT NULL END",
                           name="ck_insemination_calvings_date"),
    )

    op.add_column("predictions", sa.Column("model_sha256", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("predictions", "model_sha256")
    op.drop_table("insemination_calvings")
    op.drop_constraint("ck_et_transfers_transfer_side", "et_transfers", type_="check")
    for column in ("notes", "transfer_difficulty", "transfer_location", "transfer_side"):
        op.drop_column("et_transfers", column)
    op.drop_constraint("ck_embryos_origin_batch", "embryos", type_="check")
    op.drop_constraint("ck_embryos_origin", "embryos", type_="check")
    op.drop_column("embryos", "origin_note")
    op.drop_column("embryos", "origin")
    op.drop_constraint("ck_client_orders_storage_years", "client_orders", type_="check")
    op.drop_column("client_orders", "storage_years")
    for table in SORTED_SEX_TABLES:
        op.drop_constraint(f"ck_{table}_sorted_sex_semen", table, type_="check")
        op.drop_constraint(f"ck_{table}_sorted_sex", table, type_="check")
        op.drop_column(table, "sorted_sex")
