"""A single-use emailed link (SRS FR1.10, FR1.24; migration 057): to set a new password, or to confirm a sign-up's address.

Only the link's SHA-256 digest is kept, as for invitations, so a copy of the database cannot be used to open one.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

RESET, CONFIRM = "reset", "confirm"


class AccountLink(Base):
    __tablename__ = "account_links"
    __table_args__ = (CheckConstraint("purpose IN ('reset', 'confirm')", name="ck_account_links_purpose"),)

    link_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(10), nullable=False)
    token_digest: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
