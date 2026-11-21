"""Phase 4b: the import and the records' safeguards (SRS FR2.26, FR2.33, FR2.50; DEC-131).

* FR2.26: `users.data_manager`, set by an administrator: a member of staff who may import files besides the
  administrators.
* FR2.33: the farms register. A farm is a site that keeps animals (`laboratories.is_farm`): every site of type Farm,
  and a site of another type that the records name as a farm (DayZee Farms is the laboratory and DayZee's own farm).
  Donors, recipients, transfers, OPU sessions and insemination cycles reference one (`farm_id`), filled from the farm
  written on each (in any letter case or spacing). A written farm that no site has becomes a farm of its own, with no
  client known; none is merged with another. An insemination cycle takes its recipient's farm. The written text stays
  as the source record. Site names are unique whatever their letter case or spacing, so a spelling cannot make a second
  farm.
* FR2.50: `reported_figures`, the figures written in client reports and summary sheets, each linked to the client and
  to the transfer it describes where one matches; never counted (filled by the importer).

Revision ID: 046_phase_4b
Revises: 045_phase_4a
"""

import sqlalchemy as sa
from alembic import op

revision = "046_phase_4b"
down_revision = "045_phase_4a"
branch_labels = None
depends_on = None

FARM_TABLES = ("donors", "recipients", "et_transfers", "opu_sessions")


def upgrade() -> None:
    bind = op.get_bind()

    # FR2.26
    op.add_column("users", sa.Column("data_manager", sa.Boolean(), nullable=False, server_default=sa.false()))

    # FR2.33: one site per name in any letter case or spacing (refused, never merged, while two share one).
    shared = bind.execute(sa.text(
        "SELECT count(*) FROM (SELECT organization_id, lower(trim(name)) FROM laboratories GROUP BY 1, 2 "
        "HAVING count(*) > 1) AS twice")).scalar()
    if shared:
        raise RuntimeError(f"{shared} site name(s) are used twice in other letter cases or spacing; an administrator "
                           "must rename them first (SRS FR2.12, FR2.33). Nothing was changed.")
    op.create_index("uq_laboratories_org_name_ci", "laboratories",
                    ["organization_id", sa.text("lower(trim(name))")], unique=True)
    op.add_column("laboratories", sa.Column("is_farm", sa.Boolean(), nullable=False, server_default=sa.false()))
    bind.execute(sa.text("UPDATE laboratories SET is_farm = true WHERE site_type = 'Farm'"))
    named = " UNION ".join(f"SELECT organization_id, lower(trim(farm_location)) AS farm FROM {t} "
                           "WHERE trim(coalesce(farm_location, '')) <> ''" for t in FARM_TABLES)
    # A site the records name as a farm keeps animals, whatever its type.
    bind.execute(sa.text(f"UPDATE laboratories l SET is_farm = true FROM ({named}) n "
                         "WHERE n.organization_id = l.organization_id AND n.farm = lower(trim(l.name))"))
    # A written farm no site has becomes a farm of its own (type Farm, no client), named as most often written.
    bind.execute(sa.text(
        "INSERT INTO laboratories (organization_id, name, site_type, is_farm, active, created_at) "
        "SELECT organization_id, spelling, 'Farm', true, true, now() FROM ("
        "  SELECT organization_id, lower(trim(farm_location)) AS farm, trim(farm_location) AS spelling, "
        "         row_number() OVER (PARTITION BY organization_id, lower(trim(farm_location)) "
        "                            ORDER BY count(*) DESC, trim(farm_location)) AS rank "
        f"  FROM ({' UNION ALL '.join(f'SELECT organization_id, farm_location FROM {t}' for t in FARM_TABLES)}) AS w "
        "  WHERE trim(coalesce(farm_location, '')) <> '' GROUP BY 1, 2, 3) AS s "
        "WHERE rank = 1 AND NOT EXISTS (SELECT 1 FROM laboratories l WHERE l.organization_id = s.organization_id "
        "AND lower(trim(l.name)) = s.farm)"))
    for table in FARM_TABLES + ("insemination_cycles",):
        op.add_column(table, sa.Column("farm_id", sa.Integer(), nullable=True))
        op.create_foreign_key(f"fk_{table}_farm", table, "laboratories", ["farm_id"], ["laboratory_id"])
        op.create_index(f"ix_{table}_farm_id", table, ["farm_id"])
    for table in FARM_TABLES:
        bind.execute(sa.text(
            f"UPDATE {table} t SET farm_id = l.laboratory_id FROM laboratories l "
            "WHERE l.organization_id = t.organization_id AND l.is_farm "
            "AND lower(trim(l.name)) = lower(trim(t.farm_location))"))
    bind.execute(sa.text("UPDATE insemination_cycles i SET farm_id = r.farm_id FROM recipients r "
                         "WHERE r.recipient_id = i.recipient_id AND i.farm_id IS NULL"))

    # FR2.50
    op.create_table(
        "reported_figures",
        sa.Column("reported_figure_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False,
                  index=True),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("source_key", sa.String(60), nullable=False),
        sa.Column("report", sa.String(300)),
        sa.Column("report_date", sa.Date()),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.client_id"), index=True),
        sa.Column("transfer_id", sa.Integer(), sa.ForeignKey("et_transfers.transfer_id"), index=True),
        sa.Column("label", sa.String(300)),
        sa.Column("value_as_written", sa.Text()),
        sa.Column("fields", sa.JSON()),
        sa.Column("matches_record", sa.Boolean()),
        sa.Column("differences", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "source_key", name="uq_reported_figures_source_key"),
        sa.CheckConstraint("source IN ('client_report', 'summary_sheet')", name="ck_reported_figures_source"),
    )


def downgrade() -> None:
    op.drop_table("reported_figures")
    for table in FARM_TABLES + ("insemination_cycles",):
        op.drop_index(f"ix_{table}_farm_id", table_name=table)
        op.drop_constraint(f"fk_{table}_farm", table, type_="foreignkey")
        op.drop_column(table, "farm_id")
    # The farms the upgrade added stay as sites (nothing below 046 refers to them by farm_id; their names are the
    # records' own text).
    op.drop_column("laboratories", "is_farm")
    op.drop_index("uq_laboratories_org_name_ci", table_name="laboratories")
    op.drop_column("users", "data_manager")
