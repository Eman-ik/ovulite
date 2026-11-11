"""Account security: sign-in lockout and the forced password change.

Three columns on ``users``, approved by the owner on 11 November 2026 (PLAN step 1.1):

* ``failed_login_count`` and ``locked_until``: five consecutive failed sign-ins lock the account for a while
  (SRS FR1.6, BR1.6: it unlocks after a configurable period, default 15 minutes, or when an administrator unlocks it).
* ``must_change_password``: after an administrator resets a password, the user sets a new one at the next sign-in
  (SRS FR1.10).

Adapted from ``020_account_security`` on integration/inshal. Not brought: its sign-up approval columns (this branch
approves sign-ups through ``organization_memberships.status``, DEC-20), its session columns (tokens here carry a session
id and a password fingerprint, so logout and a password change already end sessions), its reset-token columns (a reset
link needs an email service, which does not exist), its role constraint, single-admin index and audit table, and its
backfill: no existing account is made to change its password.

Revision ID: 019_account_security
Revises: 018_embryo_ai_assessment
"""

import sqlalchemy as sa
from alembic import op

revision = "019_account_security"
down_revision = "018_embryo_ai_assessment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("failed_login_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("users", "must_change_password")
    op.drop_column("users", "locked_until")
    op.drop_column("users", "failed_login_count")
