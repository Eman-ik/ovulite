"""An animal's earlier tag, kept when its tag is changed, so a search finds it by either (SRS FR2.7; Phase 4a, migration
045). Written by the recipient and donor update routes; never edited."""
from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin


class PreviousTag(OrganizationScopedMixin, Base):
    __tablename__ = "previous_tags"

    previous_tag_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    record_type: Mapped[str] = mapped_column(String(20), nullable=False)
    record_id: Mapped[int] = mapped_column(Integer, nullable=False)
    tag: Mapped[str] = mapped_column(String(50), nullable=False)
    # SRS FR2.29 (migration 050): the tag that replaced it; empty on the rows kept before.
    new_tag: Mapped[Optional[str]] = mapped_column(String(50))
    replaced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    replaced_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))

    __table_args__ = (
        CheckConstraint("record_type IN ('recipient', 'donor')", name="ck_previous_tags_record_type"),
        Index("ix_previous_tags_lookup", "organization_id", "record_type", "tag"),
    )
