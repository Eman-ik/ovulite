"""A model version in the registry (SRS FR5.23, BR5.15; migration 054, DEC-145).

candidate → approved (its evaluation reviewed, the owner's approval written down) → serving → retired. A retired version can
serve again (the previous one is restored). One version of each model serves; the server's deployment, not an
organization, so the table carries no organization_id.
"""
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

PREGNANCY, GRADER = "pregnancy", "embryo_grader"
CANDIDATE, APPROVED, SERVING, RETIRED = "candidate", "approved", "serving", "retired"


class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("kind", "version", name="uq_model_versions_version"),
        CheckConstraint("kind IN ('pregnancy', 'embryo_grader')", name="ck_model_versions_kind"),
        CheckConstraint("status IN ('candidate', 'approved', 'serving', 'retired')", name="ck_model_versions_status"),
        CheckConstraint("status = 'candidate' OR status = 'retired' OR review IS NOT NULL", name="ck_model_versions_reviewed"),
        Index("uq_model_versions_serving", "kind", unique=True, postgresql_where=text("status = 'serving'"),
              sqlite_where=text("status = 'serving'")),
    )

    model_version_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    version: Mapped[str] = mapped_column(String(100), nullable=False)
    sha256: Mapped[Optional[str]] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    trained_at: Mapped[Optional[str]] = mapped_column(String(40))
    evaluation: Mapped[Any] = mapped_column(JSON, nullable=False)
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    review: Mapped[Optional[str]] = mapped_column(Text)
    owner_approval: Mapped[Optional[str]] = mapped_column(Text)
    reviewed_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    serving_since: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    served_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    serve_reason: Mapped[Optional[str]] = mapped_column(Text)
    retired_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
