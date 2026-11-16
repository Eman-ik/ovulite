"""Review flags as records with a lifecycle (PLAN step 3.2; the owner's go-ahead, "go ahead to each", on 16 November
2026, DEC-104; SRS FR2.48, UC-31, §3.12.13).

The importer kept each open question on a transfer in ``case_metadata.data.review_flags`` (183 on 136 transfers in the
development database), with no way to answer or close one. ``review_flags`` keeps each as a record: Open, Answered (the
vet team's answer recorded) and Closed (an administrator records the action taken, or "not an issue"). The 183 are
copied here as Open; the JSON stays as it is, as the import's own record. Nothing is resolved by the migration.

Revision ID: 032_review_flags
Revises: 031_alert_and_prediction_states
"""

import hashlib
import json

import sqlalchemy as sa
from alembic import op

revision = "032_review_flags"
down_revision = "031_alert_and_prediction_states"
branch_labels = None
depends_on = None


def _source_key(transfer_id: int, kind: str, detail: str) -> str:
    # The same key as app/services/review_flags.py source_key(), so the importer never copies a flag twice.
    digest = hashlib.sha1((detail or "").encode("utf-8")).hexdigest()[:16]
    return f"transfer:{transfer_id}|{kind}|{digest}"[:300]


def upgrade() -> None:
    op.create_table(
        "review_flags",
        sa.Column("flag_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("record_type", sa.String(30), nullable=False),
        sa.Column("transfer_id", sa.Integer(), sa.ForeignKey("et_transfers.transfer_id")),
        sa.Column("record_key", sa.String(100)),
        sa.Column("kind", sa.String(60), nullable=False),
        sa.Column("detail", sa.Text()),
        sa.Column("source", sa.String(20), nullable=False, server_default="import"),
        sa.Column("source_key", sa.String(300), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="Open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("answer", sa.Text()),
        sa.Column("answered_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("answered_at", sa.DateTime(timezone=True)),
        sa.Column("action_taken", sa.Text()),
        sa.Column("not_an_issue", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("closed_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("organization_id", "source_key", name="uq_review_flags_source_key"),
        sa.CheckConstraint("status IN ('Open', 'Answered', 'Closed')", name="ck_review_flags_status"),
        sa.CheckConstraint("status <> 'Answered' OR (answer IS NOT NULL AND answered_at IS NOT NULL)",
                           name="ck_review_flags_answered"),
        sa.CheckConstraint("status <> 'Closed' OR (action_taken IS NOT NULL AND closed_at IS NOT NULL)",
                           name="ck_review_flags_closed"),
        sa.CheckConstraint("record_type <> 'transfer' OR transfer_id IS NOT NULL", name="ck_review_flags_transfer"),
    )
    op.create_index("ix_review_flags_organization_id", "review_flags", ["organization_id"])
    op.create_index("ix_review_flags_transfer_id", "review_flags", ["transfer_id"])
    op.create_index("ix_review_flags_status", "review_flags", ["status"])

    bind = op.get_bind()
    flags = sa.table("review_flags", *(sa.column(c) for c in (
        "organization_id", "record_type", "transfer_id", "kind", "detail", "source", "source_key", "status")))
    rows, seen = [], set()
    for organization_id, transfer_id, data in bind.execute(
            sa.text("SELECT organization_id, transfer_id, data FROM case_metadata WHERE transfer_id IS NOT NULL")):
        data = json.loads(data) if isinstance(data, str) else (data or {})
        for flag in data.get("review_flags") or []:
            if not isinstance(flag, dict) or not flag.get("kind"):
                continue
            key = _source_key(transfer_id, flag["kind"], flag.get("detail") or "")
            if (organization_id, key) in seen:
                continue
            seen.add((organization_id, key))
            rows.append({"organization_id": organization_id, "record_type": "transfer", "transfer_id": transfer_id,
                         "kind": str(flag["kind"])[:60], "detail": flag.get("detail"), "source": "import",
                         "source_key": key, "status": "Open"})
    if rows:
        op.bulk_insert(flags, rows)


def downgrade() -> None:
    bind = op.get_bind()
    acted = bind.execute(sa.text("SELECT count(*) FROM review_flags WHERE status <> 'Open' OR source <> 'import'")).scalar()
    if acted:
        raise RuntimeError(f"{acted} review flags were answered, closed or raised by hand. Downgrading would lose that; "
                           "deal with them first. (The imported questions stay in case_metadata.)")
    op.drop_table("review_flags")
