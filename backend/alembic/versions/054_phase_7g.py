"""Phase 7g: the model registry, retrain requests, the image's details and retracted papers (SRS FR5.15, FR5.23, FR6.6,
FR6.15, FR9.16; DEC-145).

* model_versions: each model version with its status (candidate, approved, serving, retired), its recorded evaluation, who
  reviewed it and the owner's approval; one serving version of each model.
* retrain_requests: what the system asked for, with its evidence; an administrator acknowledges it. Nothing retrains.
* embryo_ai_assessments.image_metadata and image_quality: what was entered with the image, and how it measured.
* literature_documents.retracted_on: a retracted paper, with the notice; it is kept and no longer answers.

Revision ID: 054_phase_7g
Revises: 053_phase_7f
"""

import sqlalchemy as sa
from alembic import op

revision = "054_phase_7g"
down_revision = "053_phase_7f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "model_versions",
        sa.Column("model_version_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("version", sa.String(100), nullable=False),
        sa.Column("sha256", sa.String(64)),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("trained_at", sa.String(40)),
        sa.Column("evaluation", sa.JSON(), nullable=False),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("review", sa.Text()),
        sa.Column("owner_approval", sa.Text()),
        sa.Column("reviewed_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("serving_since", sa.DateTime(timezone=True)),
        sa.Column("served_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("serve_reason", sa.Text()),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("kind", "version", name="uq_model_versions_version"),
        sa.CheckConstraint("kind IN ('pregnancy', 'embryo_grader')", name="ck_model_versions_kind"),
        sa.CheckConstraint("status IN ('candidate', 'approved', 'serving', 'retired')", name="ck_model_versions_status"),
        sa.CheckConstraint("status = 'candidate' OR status = 'retired' OR review IS NOT NULL", name="ck_model_versions_reviewed"),
    )
    op.create_index("uq_model_versions_serving", "model_versions", ["kind"], unique=True,
                    postgresql_where=sa.text("status = 'serving'"))
    op.create_table(
        "retrain_requests",
        sa.Column("request_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id", ondelete="RESTRICT"),
                  nullable=False, index=True),
        sa.Column("model", sa.String(150), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("new_outcomes", sa.Integer(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="Open"),
        sa.Column("acknowledged_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True)),
        sa.Column("acknowledgement", sa.Text()),
        sa.CheckConstraint("status IN ('Open', 'Acknowledged')", name="ck_retrain_requests_status"),
        sa.CheckConstraint("CASE WHEN status = 'Acknowledged' THEN acknowledged_at IS NOT NULL AND acknowledgement IS NOT NULL "
                           "ELSE TRUE END", name="ck_retrain_requests_acknowledged"),
    )
    op.add_column("embryo_ai_assessments", sa.Column("image_metadata", sa.JSON()))
    op.add_column("embryo_ai_assessments", sa.Column("image_quality", sa.JSON()))
    op.add_column("literature_documents", sa.Column("retracted_on", sa.Date()))
    op.add_column("literature_documents", sa.Column("retraction_note", sa.Text()))
    op.add_column("literature_documents", sa.Column("retraction_source", sa.String(2000)))
    op.create_check_constraint("ck_literature_retraction", "literature_documents",
                               "retracted_on IS NULL OR retraction_note IS NOT NULL")


def downgrade() -> None:
    op.drop_constraint("ck_literature_retraction", "literature_documents", type_="check")
    for column in ("retraction_source", "retraction_note", "retracted_on"):
        op.drop_column("literature_documents", column)
    op.drop_column("embryo_ai_assessments", "image_quality")
    op.drop_column("embryo_ai_assessments", "image_metadata")
    op.drop_table("retrain_requests")
    op.drop_index("uq_model_versions_serving", table_name="model_versions")
    op.drop_table("model_versions")
