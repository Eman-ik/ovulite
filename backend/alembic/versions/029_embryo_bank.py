"""The frozen embryo bank (PLAN step 3.2; the owner's go-ahead, "go ahead to each", on 16 November 2026, DEC-101;
SRS FR3.16 to FR3.20, FR3.23).

A frozen embryo had a freezing date and a cane number and nothing else: no place in the bank, no owner, no record of
a move or a thaw. ``storage_locations`` is the controlled list of straw positions (tank, canister, cane, position);
embryos get their freezing method, operator and straw label, their current place (one embryo per straw), their owner
(a client and the order line, or the programme) and a storage end date; ``embryo_moves`` and ``embryo_thaws`` record
every placement or move and the thaw. Embryos gain the status Thawed. No existing row changes: the datasets hold no
storage place, owner, move or thaw.

Revision ID: 029_embryo_bank
Revises: 028_record_versions
"""

import sqlalchemy as sa
from alembic import op

revision = "029_embryo_bank"
down_revision = "028_record_versions"
branch_labels = None
depends_on = None

OLD_STATUSES = "('In Culture', 'Transferable', 'Frozen', 'Assigned', 'Transferred', 'Discarded')"
NEW_STATUSES = "('In Culture', 'Transferable', 'Frozen', 'Thawed', 'Assigned', 'Transferred', 'Discarded')"
EMBRYO_COLUMNS = ("freezing_method", "frozen_by_technician_id", "straw_label", "storage_location_id", "owner_client_id",
                  "order_line_id", "storage_end_date")


def upgrade() -> None:
    op.create_table(
        "storage_locations",
        sa.Column("location_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("tank", sa.String(40), nullable=False),
        sa.Column("canister", sa.String(40), nullable=False),
        sa.Column("cane", sa.String(40), nullable=False),
        sa.Column("position", sa.String(20), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "tank", "canister", "cane", "position",
                            name="uq_storage_locations_place"),
    )
    op.create_index("ix_storage_locations_organization_id", "storage_locations", ["organization_id"])

    with op.batch_alter_table("embryos") as batch:
        batch.add_column(sa.Column("freezing_method", sa.String(30)))
        batch.add_column(sa.Column("frozen_by_technician_id", sa.Integer()))
        batch.add_column(sa.Column("straw_label", sa.String(60)))
        batch.add_column(sa.Column("storage_location_id", sa.Integer()))
        batch.add_column(sa.Column("owner_client_id", sa.Integer()))
        batch.add_column(sa.Column("order_line_id", sa.Integer()))
        batch.add_column(sa.Column("storage_end_date", sa.Date()))
        batch.create_foreign_key("fk_embryos_frozen_by_technician_id", "technicians", ["frozen_by_technician_id"],
                                 ["technician_id"])
        batch.create_foreign_key("fk_embryos_storage_location_id", "storage_locations", ["storage_location_id"],
                                 ["location_id"])
        batch.create_foreign_key("fk_embryos_owner_client_id", "clients", ["owner_client_id"], ["client_id"])
        batch.create_foreign_key("fk_embryos_order_line_id", "client_order_lines", ["order_line_id"], ["line_id"])
        batch.create_check_constraint(
            "ck_embryos_freezing_method",
            "freezing_method IS NULL OR freezing_method IN ('Slow freezing', 'Vitrification', 'Direct transfer', 'Other')")
        batch.drop_constraint("ck_embryos_status", type_="check")
        batch.create_check_constraint("ck_embryos_status", f"status IS NULL OR status IN {NEW_STATUSES}")
    op.create_index("uq_embryos_storage_location", "embryos", ["storage_location_id"], unique=True,
                    postgresql_where=sa.text("storage_location_id IS NOT NULL AND voided_at IS NULL"))

    op.create_table(
        "embryo_moves",
        sa.Column("move_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("embryo_id", sa.Integer(), sa.ForeignKey("embryos.embryo_id"), nullable=False),
        sa.Column("from_location_id", sa.Integer(), sa.ForeignKey("storage_locations.location_id")),
        sa.Column("to_location_id", sa.Integer(), sa.ForeignKey("storage_locations.location_id"), nullable=False),
        sa.Column("moved_on", sa.Date(), nullable=False),
        sa.Column("technician_id", sa.Integer(), sa.ForeignKey("technicians.technician_id")),
        sa.Column("recorded_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_embryo_moves_organization_id", "embryo_moves", ["organization_id"])
    op.create_index("ix_embryo_moves_embryo_id", "embryo_moves", ["embryo_id"])

    op.create_table(
        "embryo_thaws",
        sa.Column("thaw_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("embryo_id", sa.Integer(), sa.ForeignKey("embryos.embryo_id"), nullable=False, unique=True),
        sa.Column("thawed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("technician_id", sa.Integer(), sa.ForeignKey("technicians.technician_id")),
        sa.Column("survived", sa.Boolean(), nullable=False),
        sa.Column("stage", sa.SmallInteger()),
        sa.Column("grade", sa.SmallInteger()),
        sa.Column("from_location_id", sa.Integer(), sa.ForeignKey("storage_locations.location_id")),
        sa.Column("transfer_id", sa.Integer(), sa.ForeignKey("et_transfers.transfer_id")),
        sa.Column("recorded_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("stage IS NULL OR stage BETWEEN 1 AND 9", name="ck_embryo_thaws_stage"),
        sa.CheckConstraint("grade IS NULL OR grade BETWEEN 1 AND 4", name="ck_embryo_thaws_grade"),
    )
    op.create_index("ix_embryo_thaws_organization_id", "embryo_thaws", ["organization_id"])
    op.create_index("ix_embryo_thaws_transfer_id", "embryo_thaws", ["transfer_id"])


def downgrade() -> None:
    bind = op.get_bind()
    kept = {table: bind.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar()
            for table in ("storage_locations", "embryo_moves", "embryo_thaws")}
    kept["embryos with bank details"] = bind.execute(sa.text(
        "SELECT count(*) FROM embryos WHERE " + " OR ".join(f"{c} IS NOT NULL" for c in EMBRYO_COLUMNS))).scalar()
    kept["thawed embryos"] = bind.execute(sa.text("SELECT count(*) FROM embryos WHERE status = 'Thawed'")).scalar()
    if any(kept.values()):
        raise RuntimeError(f"The bank holds records ({', '.join(f'{k}: {v}' for k, v in kept.items() if v)}). "
                           "Downgrading would lose them; deal with them first.")
    op.drop_table("embryo_thaws")
    op.drop_table("embryo_moves")
    op.drop_index("uq_embryos_storage_location", table_name="embryos")
    with op.batch_alter_table("embryos") as batch:
        batch.drop_constraint("ck_embryos_status", type_="check")
        batch.create_check_constraint("ck_embryos_status", f"status IS NULL OR status IN {OLD_STATUSES}")
        batch.drop_constraint("ck_embryos_freezing_method", type_="check")
        for name in ("frozen_by_technician_id", "storage_location_id", "owner_client_id", "order_line_id"):
            batch.drop_constraint(f"fk_embryos_{name}", type_="foreignkey")
        for column in EMBRYO_COLUMNS:
            batch.drop_column(column)
    op.drop_table("storage_locations")
