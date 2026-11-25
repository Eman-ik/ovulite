"""A visitor's question from the public results page (SRS FR1.25; migration 055, DEC-150).

A visitor has no account: they leave their name, email, phone number and question, and an administrator answers by
WhatsApp or email and marks it handled. Handling one changes no other record. Audited (FR10.3).
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin


class PublicInquiry(OrganizationScopedMixin, Base):
    __tablename__ = "public_inquiries"

    inquiry_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)  # with its country, "+923001234567"
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="Open", server_default="Open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    handled_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    handled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (CheckConstraint("status IN ('Open', 'Handled')", name="ck_public_inquiries_status"),)
