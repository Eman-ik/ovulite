"""A prospective client's consultation request (SRS FR1.25, UC-26; migration 030, DEC-102).

An approved viewer asks for a consultation with a short message. Administrators see the requests in the application and
mark them handled; the viewer sees each request's status. Handling a request changes no other record. Audited (FR10.3).
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin

CONSULTATION_STATUSES = ("Open", "Handled")


class ConsultationRequest(OrganizationScopedMixin, Base):
    __tablename__ = "consultation_requests"

    request_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    requester_user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), nullable=False, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="Open", server_default="Open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    handled_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    handled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("status IN ('Open', 'Handled')", name="ck_consultation_requests_status"),
    )
