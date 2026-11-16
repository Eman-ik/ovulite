"""Sign-up reasons and consultation requests (PLAN step 3.2; the owner's go-ahead, "go ahead to each", on 16 November
2026, DEC-102; SRS FR1.12, FR1.25).

A prospective client signed up with a name, an email and a password only, and had no way to ask for a consultation.
``users`` gains the sign-up's phone, farm or business name and the reason for signing up, which the approval queue
shows; ``consultation_requests`` keeps each request (who, when, the message, Open or Handled). No existing row changes.

Revision ID: 030_signup_and_consultations
Revises: 029_embryo_bank
"""

import sqlalchemy as sa
from alembic import op

revision = "030_signup_and_consultations"
down_revision = "029_embryo_bank"
branch_labels = None
depends_on = None

USER_COLUMNS = ("phone", "business_name", "signup_reason")


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("phone", sa.String(40)))
        batch.add_column(sa.Column("business_name", sa.String(200)))
        batch.add_column(sa.Column("signup_reason", sa.Text()))
    op.create_table(
        "consultation_requests",
        sa.Column("request_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("requester_user_id", sa.Integer(), sa.ForeignKey("users.user_id"), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="Open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("handled_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("handled_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('Open', 'Handled')", name="ck_consultation_requests_status"),
    )
    op.create_index("ix_consultation_requests_organization_id", "consultation_requests", ["organization_id"])
    op.create_index("ix_consultation_requests_requester_user_id", "consultation_requests", ["requester_user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    requests = bind.execute(sa.text("SELECT count(*) FROM consultation_requests")).scalar()
    signups = bind.execute(sa.text(
        "SELECT count(*) FROM users WHERE " + " OR ".join(f"{c} IS NOT NULL" for c in USER_COLUMNS))).scalar()
    if requests or signups:
        raise RuntimeError(f"{requests} consultation requests and {signups} sign-ups' details are kept. Downgrading "
                           "would lose them; deal with them first.")
    op.drop_table("consultation_requests")
    with op.batch_alter_table("users") as batch:
        for column in USER_COLUMNS:
            batch.drop_column(column)
