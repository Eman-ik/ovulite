"""A review flag: an open question in the data, kept for the vet team instead of guessed (SRS FR2.48, §3.12.13;
migration 032, DEC-104).

Open → Answered (the vet team's answer recorded) → Closed (an administrator records the action taken), or Open → Closed
as "not an issue" with a reason. An administrator's answer closes the flag in the same step, the answer standing as the
action taken (DEC-170). Never closed without a person.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin

OPEN, ANSWERED, CLOSED = "Open", "Answered", "Closed"


class ReviewFlag(OrganizationScopedMixin, Base):
    __tablename__ = "review_flags"
    __table_args__ = (
        UniqueConstraint("organization_id", "source_key", name="uq_review_flags_source_key"),
        CheckConstraint("status IN ('Open', 'Answered', 'Closed')", name="ck_review_flags_status"),
        CheckConstraint("status <> 'Answered' OR (answer IS NOT NULL AND answered_at IS NOT NULL)",
                        name="ck_review_flags_answered"),
        CheckConstraint("status <> 'Closed' OR (action_taken IS NOT NULL AND closed_at IS NOT NULL)",
                        name="ck_review_flags_closed"),
        CheckConstraint("record_type <> 'transfer' OR transfer_id IS NOT NULL", name="ck_review_flags_transfer"),
    )

    flag_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    record_type: Mapped[str] = mapped_column(String(30), nullable=False)
    transfer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("et_transfers.transfer_id"), index=True)
    record_key: Mapped[Optional[str]] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(60), nullable=False)
    detail: Mapped[Optional[str]] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="import", server_default="import")
    # Keeps an import from copying the same question twice.
    source_key: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default=OPEN, server_default=OPEN, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    answer: Mapped[Optional[str]] = mapped_column(Text)
    answered_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    answered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    action_taken: Mapped[Optional[str]] = mapped_column(Text)
    not_an_issue: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    closed_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
