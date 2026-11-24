"""Phase 7f: quality control's runs, and one history for a renamed operator or a merged medium (SRS FR8.2, FR8.7, FR8.14,
FR8.16; DEC-144).

* qc_runs: each run an administrator makes, with its settings, what it read and every alert it raised.
* anomalies.run_key: the run whose alert a person acted on. Their fingerprints become the finding's (subject, measure,
  month), without the method that saw it, so the same issue is one alert however many methods see it.
* technicians.same_person_as_id and controlled_list_items.merged_into_id: the record whose history this one's joins.

Revision ID: 053_phase_7f
Revises: 052_phase_7e
"""

import sqlalchemy as sa
from alembic import op

revision = "053_phase_7f"
down_revision = "052_phase_7e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "qc_runs",
        sa.Column("qc_run_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id", ondelete="RESTRICT"),
                  nullable=False, index=True),
        sa.Column("run_key", sa.String(20), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("run_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("run_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id"), nullable=False),
        sa.Column("records", sa.Integer(), nullable=False),
        sa.Column("observations", sa.Integer(), nullable=False),
        sa.Column("settings", sa.JSON(), nullable=False),
        sa.Column("software_version", sa.String(20), nullable=False),
        sa.Column("alerts", sa.JSON(), nullable=False),
        sa.Column("new_alerts", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("status IN ('complete', 'stopped')", name="ck_qc_runs_status"),
        sa.CheckConstraint("CASE WHEN status = 'stopped' THEN reason IS NOT NULL ELSE TRUE END", name="ck_qc_runs_reason"),
    )
    op.add_column("anomalies", sa.Column("run_key", sa.String(20)))
    op.add_column("technicians", sa.Column("same_person_as_id", sa.Integer(),
                                           sa.ForeignKey("technicians.technician_id", ondelete="RESTRICT")))
    op.add_column("technicians", sa.Column("same_person_reason", sa.String(300)))
    op.create_check_constraint("ck_technicians_same_person", "technicians",
                               "same_person_as_id IS NULL OR (same_person_as_id <> technician_id AND "
                               "same_person_reason IS NOT NULL)")
    op.add_column("controlled_list_items", sa.Column("merged_into_id", sa.Integer(),
                                                     sa.ForeignKey("controlled_list_items.item_id", ondelete="RESTRICT")))
    op.add_column("controlled_list_items", sa.Column("merged_reason", sa.String(300)))
    op.create_check_constraint("ck_controlled_list_merged", "controlled_list_items",
                               "merged_into_id IS NULL OR (merged_into_id <> item_id AND merged_reason IS NOT NULL)")

    # The acted-on alerts' fingerprints, as the new rule writes them. One that would collide keeps its old text.
    bind = op.get_bind()
    people = {(o, n): i for i, o, n in bind.execute(sa.text("SELECT technician_id, organization_id, name FROM technicians"))}
    taken = set()
    for row in bind.execute(sa.text("SELECT anomaly_id, organization_id, entity_type, entity_id, metric, period "
                                    "FROM anomalies ORDER BY anomaly_id")).all():
        if row.entity_type == "system_metric":
            key = f"programme|programme|{row.metric}|{row.period or ''}"
        elif row.entity_type == "technician_batch" and "/" in (row.entity_id or ""):
            name = row.entity_id.rsplit("/", 1)[0]
            if (row.organization_id, name) not in people:
                continue
            key = f"operator|technician:{people[(row.organization_id, name)]}|{row.metric}|{row.period or ''}"
        else:
            continue
        if (row.organization_id, key) in taken:
            continue
        taken.add((row.organization_id, key))
        bind.execute(sa.text("UPDATE anomalies SET fingerprint = :f WHERE anomaly_id = :i"),
                     {"f": key[:300], "i": row.anomaly_id})


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text(
        "UPDATE anomalies SET fingerprint = left(anomaly_type || '|' || coalesce(entity_type, '') || '|' || "
        "coalesce(entity_id, '') || '|' || coalesce(metric, '') || '|' || coalesce(period, ''), 300)"))
    op.drop_constraint("ck_controlled_list_merged", "controlled_list_items", type_="check")
    op.drop_column("controlled_list_items", "merged_reason")
    op.drop_column("controlled_list_items", "merged_into_id")
    op.drop_constraint("ck_technicians_same_person", "technicians", type_="check")
    op.drop_column("technicians", "same_person_reason")
    op.drop_column("technicians", "same_person_as_id")
    op.drop_column("anomalies", "run_key")
    op.drop_table("qc_runs")
