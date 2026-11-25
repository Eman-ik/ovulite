"""A recipient evaluation keeps a quarter-point body condition (SRS FR4.1, DR-1; DEC-154).

* recipient_evaluations.body_condition_score was NUMERIC(3,1), so PostgreSQL stored a recorded 3.25 as 3.3 without an error. The score is
  judged in quarter points, as on a transfer (et_transfers.bc_score, NUMERIC(4,2)). Nothing stored is changed: a rounded value is not
  guessed back.

Revision ID: 058_evaluation_bcs
Revises: 057_account_links
"""

import sqlalchemy as sa
from alembic import op

revision = "058_evaluation_bcs"
down_revision = "057_account_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("recipient_evaluations", "body_condition_score", existing_type=sa.Numeric(3, 1), type_=sa.Numeric(4, 2), existing_nullable=True)


def downgrade() -> None:
    op.alter_column("recipient_evaluations", "body_condition_score", existing_type=sa.Numeric(4, 2), type_=sa.Numeric(3, 1), existing_nullable=True)
