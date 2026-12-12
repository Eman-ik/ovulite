"""An embryo's code, EM-<year>-<nnnn> (the review's item 12, the owner's choice of 12 December 2026, DEC-188).

* embryos.code: given by the server on every flush (app/services/embryo_codes.py), never written by a request; one per
  organization (a partial unique index). The year is the embryo's OPU day's, else its freezing day's, else the day it
  was recorded; the numbers count on within the year.
* Every embryo already recorded, voided ones too, is given its code here, the oldest first (by that day, then id).
  The downgrade drops the column.

Revision ID: 070_embryo_codes
Revises: 069_client_told_message
"""

import sqlalchemy as sa
from alembic import op

revision = "070_embryo_codes"
down_revision = "069_client_told_message"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("embryos", sa.Column("code", sa.String(20), nullable=True))
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT embryo_id, organization_id, opu_date, freezing_date, created_at FROM embryos "
                                "WHERE code IS NULL")).fetchall()

    def day(row):
        return row.opu_date or row.freezing_date or row.created_at.date()

    counters: dict[tuple[int, int], int] = {}
    for row in sorted(rows, key=lambda r: (day(r), r.embryo_id)):
        key = (row.organization_id, day(row).year)
        counters[key] = counters.get(key, 0) + 1
        bind.execute(sa.text("UPDATE embryos SET code = :code WHERE embryo_id = :id"),
                     {"code": f"EM-{key[1]}-{counters[key]:04d}", "id": row.embryo_id})
    op.create_index("uq_embryos_org_code", "embryos", ["organization_id", "code"], unique=True,
                    postgresql_where=sa.text("code IS NOT NULL"), sqlite_where=sa.text("code IS NOT NULL"))


def downgrade() -> None:
    op.drop_index("uq_embryos_org_code", table_name="embryos")
    op.drop_column("embryos", "code")
