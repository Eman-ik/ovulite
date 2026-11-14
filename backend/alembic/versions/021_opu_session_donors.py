"""Several donors per OPU session (schema proposal change 1; approved by the owner on 14 November 2026, DEC-94).

The lab sometimes collects two cows' oocytes in one session. ``opu_sessions.donor_id`` held one donor, so the
importer held back 135 pooled sessions and their 136 IVF batches. A new table, ``opu_session_donors``, lists each
session's donors in the order recorded; every existing session gets its one row here. ``opu_sessions.donor_id``
becomes optional and means "the donor, when there is exactly one". Session totals stay on the session: they are never
split between donors, because nothing records how they split.

Downgrade refuses while any session has no single donor, rather than credit one cow with another's oocytes.

Revision ID: 021_opu_session_donors
Revises: 020_cl_measure_precision
"""

import sqlalchemy as sa
from alembic import op

revision = "021_opu_session_donors"
down_revision = "020_cl_measure_precision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "opu_session_donors",
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("opu_id", sa.Integer(), sa.ForeignKey("opu_sessions.opu_id", ondelete="CASCADE"), nullable=False),
        sa.Column("donor_id", sa.Integer(), sa.ForeignKey("donors.donor_id"), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("donor_tag_as_recorded", sa.String(100)),
        sa.Column("oocytes_recovered", sa.Integer()),
        sa.Column("notes", sa.Text()),
        sa.PrimaryKeyConstraint("opu_id", "donor_id"),
        sa.UniqueConstraint("opu_id", "position", name="uq_opu_session_donors_position"),
        sa.CheckConstraint("position >= 1", name="ck_opu_session_donors_position"),
    )
    op.create_index("ix_opu_session_donors_organization_id", "opu_session_donors", ["organization_id"])
    op.create_index("ix_opu_session_donors_org_donor", "opu_session_donors", ["organization_id", "donor_id"])
    op.execute("""
        INSERT INTO opu_session_donors (organization_id, opu_id, donor_id, position)
        SELECT organization_id, opu_id, donor_id, 1 FROM opu_sessions WHERE donor_id IS NOT NULL
    """)
    with op.batch_alter_table("opu_sessions") as batch:
        batch.alter_column("donor_id", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    bind = op.get_bind()
    without = bind.execute(sa.text("SELECT count(*) FROM opu_sessions WHERE donor_id IS NULL")).scalar()
    if without:
        raise RuntimeError(f"{without} OPU sessions have no single donor (pooled). Downgrading would credit one cow "
                           "with another's oocytes; remove or split those sessions first.")
    with op.batch_alter_table("opu_sessions") as batch:
        batch.alter_column("donor_id", existing_type=sa.Integer(), nullable=False)
    op.drop_index("ix_opu_session_donors_org_donor", table_name="opu_session_donors")
    op.drop_index("ix_opu_session_donors_organization_id", table_name="opu_session_donors")
    op.drop_table("opu_session_donors")
