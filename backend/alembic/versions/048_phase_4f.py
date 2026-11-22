"""Phase 4f: an account's version (SRS REL-8; DEC-134).

Every other record people edit has carried `version` since migration 028; accounts did not, because every sign-in
writes to them. `users.version` is raised by every change but a sign-in's bookkeeping (`app/models/user.py`), so an
administrator's save over a newer change to the same account is refused, naming who changed it and when. Existing
accounts start at 1.

Revision ID: 048_phase_4f
Revises: 047_phase_4
"""

import sqlalchemy as sa
from alembic import op

revision = "048_phase_4f"
down_revision = "047_phase_4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.create_check_constraint("ck_users_version", "users", "version >= 1")


def downgrade() -> None:
    op.drop_constraint("ck_users_version", "users", type_="check")
    op.drop_column("users", "version")
