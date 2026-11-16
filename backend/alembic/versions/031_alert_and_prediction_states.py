"""QC-alert and prediction states (PLAN step 3.2; the owner's go-ahead, "go ahead to each", on 16 November 2026,
DEC-103; SRS FR8.5, FR8.6, FR5.20, FR5.21, §3.12.10, §3.12.12).

QC alerts were computed on every request and forgotten: nobody could acknowledge or resolve one. ``anomalies`` (created
in migration 001 and never written to) now keeps the alerts a person has acted on, keyed by a fingerprint of what was
detected: who acknowledged it and when, to whom it is assigned, and who resolved it, when and how. An alert nobody has
acted on stays Open and is not stored, so a new run replaces exactly the Open alerts.

A prediction could be "selected" at any time, for any number per transfer, even after the outcome was known.
``predictions`` gains ``is_retrospective`` (made after the transfer's outcome was recorded) and who marked one used and
when; at most one prediction per transfer is used, never a retrospective one.

Both tables are empty in the development database; the upgrade refuses if ``anomalies`` holds rows no code wrote, or if
existing predictions break the new rules. No existing row changes.

Revision ID: 031_alert_and_prediction_states
Revises: 030_signup_and_consultations
"""

import sqlalchemy as sa
from alembic import op

revision = "031_alert_and_prediction_states"
down_revision = "030_signup_and_consultations"
branch_labels = None
depends_on = None

ALERT_COLUMNS = ("fingerprint", "metric", "period", "status", "snapshot", "assigned_to_user_id",
                 "acknowledged_by_user_id", "acknowledged_at", "acknowledgement_note", "resolved_by_user_id",
                 "resolved_at", "resolution")
ALERT_USER_KEYS = ("assigned_to_user_id", "acknowledged_by_user_id", "resolved_by_user_id")
USED_RULE = "NOT selected_for_case OR (transfer_id IS NOT NULL AND NOT is_retrospective)"


def upgrade() -> None:
    bind = op.get_bind()
    stray = bind.execute(sa.text("SELECT count(*) FROM anomalies")).scalar()
    if stray:
        raise RuntimeError(f"anomalies holds {stray} rows that no code wrote; look at them before upgrading.")
    doubled = bind.execute(sa.text(
        "SELECT count(*) FROM (SELECT transfer_id FROM predictions WHERE selected_for_case AND transfer_id IS NOT NULL "
        "GROUP BY transfer_id HAVING count(*) > 1) d")).scalar()
    unlinked = bind.execute(sa.text(
        "SELECT count(*) FROM predictions WHERE selected_for_case AND transfer_id IS NULL")).scalar()
    if doubled or unlinked:
        raise RuntimeError(f"{doubled} transfers have more than one selected prediction and {unlinked} selected "
                           "predictions have no transfer; settle which one counts before upgrading.")

    with op.batch_alter_table("anomalies") as batch:
        batch.add_column(sa.Column("fingerprint", sa.String(300), nullable=False))
        batch.add_column(sa.Column("metric", sa.String(100)))
        batch.add_column(sa.Column("period", sa.String(50)))
        batch.add_column(sa.Column("status", sa.String(15), nullable=False, server_default="Acknowledged"))
        batch.add_column(sa.Column("snapshot", sa.JSON()))
        batch.add_column(sa.Column("assigned_to_user_id", sa.Integer()))
        batch.add_column(sa.Column("acknowledged_by_user_id", sa.Integer(), nullable=False))
        batch.add_column(sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=False,
                                   server_default=sa.func.now()))
        batch.add_column(sa.Column("acknowledgement_note", sa.Text()))
        batch.add_column(sa.Column("resolved_by_user_id", sa.Integer()))
        batch.add_column(sa.Column("resolved_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("resolution", sa.Text()))
        for key in ALERT_USER_KEYS:
            batch.create_foreign_key(f"fk_anomalies_{key}", "users", [key], ["user_id"])
        batch.create_unique_constraint("uq_anomalies_organization_fingerprint", ["organization_id", "fingerprint"])
        batch.create_check_constraint("ck_anomalies_status", "status IN ('Acknowledged', 'Resolved')")
        batch.create_check_constraint(
            "ck_anomalies_resolved", "status <> 'Resolved' OR (resolved_at IS NOT NULL AND resolution IS NOT NULL)")

    with op.batch_alter_table("predictions") as batch:
        batch.add_column(sa.Column("is_retrospective", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("used_marked_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("used_marked_by_user_id", sa.Integer()))
        batch.create_foreign_key("fk_predictions_used_marked_by_user_id", "users", ["used_marked_by_user_id"],
                                 ["user_id"])
        batch.create_check_constraint("ck_predictions_used", USED_RULE)
    op.create_index("uq_predictions_one_used_per_transfer", "predictions", ["transfer_id"], unique=True,
                    postgresql_where=sa.text("selected_for_case"), sqlite_where=sa.text("selected_for_case"))


def downgrade() -> None:
    bind = op.get_bind()
    alerts = bind.execute(sa.text("SELECT count(*) FROM anomalies")).scalar()
    marked = bind.execute(sa.text(
        "SELECT count(*) FROM predictions WHERE is_retrospective OR used_marked_at IS NOT NULL")).scalar()
    if alerts or marked:
        raise RuntimeError(f"{alerts} acknowledged or resolved QC alerts and {marked} predictions' states are kept. "
                           "Downgrading would lose them; deal with them first.")
    op.drop_index("uq_predictions_one_used_per_transfer", table_name="predictions")
    with op.batch_alter_table("predictions") as batch:
        batch.drop_constraint("ck_predictions_used", type_="check")
        batch.drop_constraint("fk_predictions_used_marked_by_user_id", type_="foreignkey")
        for column in ("used_marked_by_user_id", "used_marked_at", "is_retrospective"):
            batch.drop_column(column)
    with op.batch_alter_table("anomalies") as batch:
        batch.drop_constraint("ck_anomalies_resolved", type_="check")
        batch.drop_constraint("ck_anomalies_status", type_="check")
        batch.drop_constraint("uq_anomalies_organization_fingerprint", type_="unique")
        for key in ALERT_USER_KEYS:
            batch.drop_constraint(f"fk_anomalies_{key}", type_="foreignkey")
        for column in reversed(ALERT_COLUMNS):
            batch.drop_column(column)
