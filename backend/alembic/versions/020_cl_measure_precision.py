"""CL size to 0.01 mm (schema proposal change 3; approved by the owner on 14 November 2026, DEC-94; PLAN step 3.2).

``et_transfers.cl_measure_mm`` was NUMERIC(5,1), so PostgreSQL rounded the ten CL sizes recorded to 0.01 mm
(10.25 became 10.3) on import. It becomes NUMERIC(5,2).

The ten values are then restored from what the workbook recorded, which the importer keeps in
``case_metadata.data.cl_size_mm``, and only where the stored value still equals that value rounded to 0.1 mm, so an
edit made since is never overwritten. Each restored value gets an audit row shaped like the ones the audit listener
writes (`app/services/audit.py`), with the migration as its actor: a migration has no ORM session or signed-in user.
On a fresh database (CI) there is nothing to restore.

``vw_et_features`` (migration 001; nothing in the code reads it) depends on the column, and PostgreSQL will not
change the type of a column a view uses: the view's current definition is read, the view dropped, and recreated
unchanged after the change.

Revision ID: 020_cl_measure_precision
Revises: 019_account_security
"""

import sqlalchemy as sa
from alembic import op

revision = "020_cl_measure_precision"
down_revision = "019_account_security"
branch_labels = None
depends_on = None

VIEW = "vw_et_features"
RESTORABLE = """
    m.transfer_id = t.transfer_id
    AND m.data->>'cl_size_mm' ~ '^[0-9]{1,3}[.][0-9]{2}$'
    AND t.cl_measure_mm IS NOT NULL
    AND round((m.data->>'cl_size_mm')::numeric, 1) = t.cl_measure_mm
    AND (m.data->>'cl_size_mm')::numeric <> t.cl_measure_mm
"""


def _change_type(new_type: sa.Numeric, old_type: sa.Numeric) -> None:
    bind = op.get_bind()
    view_sql = None
    if bind.execute(sa.text("SELECT to_regclass(:name)"), {"name": VIEW}).scalar() is not None:
        view_sql = bind.execute(sa.text("SELECT pg_get_viewdef(CAST(:name AS regclass), true)"), {"name": VIEW}).scalar()
        op.execute(f"DROP VIEW {VIEW}")
    op.alter_column("et_transfers", "cl_measure_mm", type_=new_type, existing_type=old_type, existing_nullable=True)
    if view_sql:
        op.execute(f"CREATE VIEW {VIEW} AS {view_sql}")


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        # SQLite has no column precision to widen; the model's declaration is what a fresh schema takes.
        return
    _change_type(sa.Numeric(5, 2), sa.Numeric(5, 1))
    # The audit rows first: the condition no longer holds once the values are restored.
    op.execute(f"""
        INSERT INTO audit_events (event_type, outcome, actor_label, organization_id, target_type, target_id, detail, message)
        SELECT 'record.updated', 'success', 'migration 020_cl_measure_precision', t.organization_id, 'et_transfer',
               CAST(t.transfer_id AS varchar), CAST('{{"changed_fields": ["cl_measure_mm"]}}' AS jsonb),
               'CL size restored to the 0.01 mm the workbook recorded'
        FROM et_transfers t, case_metadata m
        WHERE {RESTORABLE}
    """)
    op.execute(f"""
        UPDATE et_transfers t SET cl_measure_mm = CAST(m.data->>'cl_size_mm' AS numeric)
        FROM case_metadata m
        WHERE {RESTORABLE}
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    # PostgreSQL rounds the restored values to 0.1 mm again.
    _change_type(sa.Numeric(5, 1), sa.Numeric(5, 2))
