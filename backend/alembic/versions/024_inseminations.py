"""Artificial insemination (PLAN step 3.2; the owner's go-ahead on 15 November 2026, DEC-96; SRS FR4.30 to FR4.36).

The workbook's 57 insemination cycles and their 201 treatment steps had no table. Three: the cycle (cow, protocol,
follicle check, decision, and the insemination itself), its treatment steps, and its pregnancy checks. The rows come
from the importer; a migration does not read dataset files.

Revision ID: 024_inseminations
Revises: 023_clients
"""

import sqlalchemy as sa
from alembic import op

revision = "024_inseminations"
down_revision = "023_clients"
branch_labels = None
depends_on = None


def _org():
    return sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "insemination_cycles",
        sa.Column("cycle_id", sa.Integer(), primary_key=True, autoincrement=True),
        _org(),
        sa.Column("code", sa.String(50)),
        sa.Column("animal_tag", sa.String(100), nullable=False),
        sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("recipients.recipient_id")),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.client_id")),
        sa.Column("laboratory_id", sa.Integer(), sa.ForeignKey("laboratories.laboratory_id")),
        sa.Column("protocol_id", sa.Integer(), sa.ForeignKey("protocols.protocol_id")),
        sa.Column("protocol_start_date", sa.Date()),
        sa.Column("follicle_check_date", sa.Date()),
        sa.Column("follicle_side", sa.String(10)),
        sa.Column("follicle_size_mm", sa.Numeric(5, 2)),
        sa.Column("follicle_finding_recorded", sa.String(100)),
        sa.Column("decision", sa.String(30), nullable=False, server_default="Not recorded"),
        sa.Column("decision_reason", sa.Text()),
        sa.Column("insemination_date", sa.Date()),
        sa.Column("insemination_time", sa.String(5)),
        sa.Column("sire_id", sa.Integer(), sa.ForeignKey("sires.sire_id")),
        sa.Column("sire_recorded", sa.String(100)),
        sa.Column("semen_type", sa.String(20)),
        sa.Column("straw_batch", sa.String(100)),
        sa.Column("technician_id", sa.Integer(), sa.ForeignKey("technicians.technician_id")),
        sa.Column("technician_recorded", sa.String(100)),
        sa.Column("body_weight_kg", sa.Numeric(6, 1)),
        sa.Column("notes", sa.Text()),
        sa.Column("source_reference", sa.Text()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "code", name="uq_insemination_cycles_org_code"),
        sa.CheckConstraint("decision IN ('Inseminated', 'Not inseminated', 'Protocol stopped', "
                           "'Natural breeding observed', 'Not recorded')", name="ck_insemination_cycles_decision"),
        sa.CheckConstraint("(decision = 'Inseminated') = (insemination_date IS NOT NULL)",
                           name="ck_insemination_cycles_date_matches_decision"),
        sa.CheckConstraint("follicle_side IS NULL OR follicle_side IN ('Left', 'Right')",
                           name="ck_insemination_cycles_follicle_side"),
        sa.CheckConstraint("semen_type IS NULL OR semen_type IN ('Conventional', 'Sexed')",
                           name="ck_insemination_cycles_semen_type"),
    )
    for column in ("organization_id", "recipient_id", "client_id", "laboratory_id"):
        op.create_index(f"ix_insemination_cycles_{column}", "insemination_cycles", [column])

    op.create_table(
        "insemination_treatments",
        sa.Column("treatment_id", sa.Integer(), primary_key=True, autoincrement=True),
        _org(),
        sa.Column("cycle_id", sa.Integer(), sa.ForeignKey("insemination_cycles.cycle_id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("step", sa.SmallInteger(), nullable=False),
        sa.Column("treatment_date", sa.Date(), nullable=False),
        sa.Column("treatment_time", sa.String(5)),
        sa.Column("treatment_recorded", sa.String(100), nullable=False),
        sa.UniqueConstraint("cycle_id", "step", name="uq_insemination_treatments_step"),
    )
    op.create_index("ix_insemination_treatments_organization_id", "insemination_treatments", ["organization_id"])
    op.create_index("ix_insemination_treatments_cycle_id", "insemination_treatments", ["cycle_id"])

    op.create_table(
        "insemination_checks",
        sa.Column("check_id", sa.Integer(), primary_key=True, autoincrement=True),
        _org(),
        sa.Column("cycle_id", sa.Integer(), sa.ForeignKey("insemination_cycles.cycle_id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("check_date", sa.Date()),
        sa.Column("result", sa.String(20), nullable=False),
        sa.Column("result_recorded", sa.String(100)),
        sa.Column("notes", sa.Text()),
        sa.UniqueConstraint("cycle_id", "check_date", name="uq_insemination_checks_date"),
        sa.CheckConstraint("result IN ('Pregnant', 'Open', 'Recheck', 'Lost')", name="ck_insemination_checks_result"),
    )
    op.create_index("ix_insemination_checks_organization_id", "insemination_checks", ["organization_id"])
    op.create_index("ix_insemination_checks_cycle_id", "insemination_checks", ["cycle_id"])


def downgrade() -> None:
    op.drop_table("insemination_checks")
    op.drop_table("insemination_treatments")
    op.drop_table("insemination_cycles")
