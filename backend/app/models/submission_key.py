"""A write request's key and the answer it got, so the same submission is never saved twice (SRS REL-9, migration 044).

The browser sends ``Idempotency-Key`` with every write; a request carrying a key already answered for that user gets the
same answer again, and one still being saved is waited for (app/middleware/idempotency.py). Rows are kept a day.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SubmissionKey(Base):
    __tablename__ = "submission_keys"

    submission_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(1000), nullable=False)
    status_code: Mapped[Optional[int]] = mapped_column(Integer)
    response_body: Mapped[Optional[bytes]] = mapped_column(LargeBinary)
    content_type: Mapped[Optional[str]] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_submission_user_key"),
                      Index("ix_submission_keys_created_at", "created_at"))
