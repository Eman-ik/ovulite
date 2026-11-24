"""A retrain request (SRS FR5.15, BR5.15; migration 054, DEC-145): what the system found, with its evidence. Nothing retrains
on its own: an administrator acknowledges the request, and a retrained model is served only after its evaluation is
reviewed and the owner approves (`model_versions`)."""
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin

OPEN, ACKNOWLEDGED = "Open", "Acknowledged"


class RetrainRequest(OrganizationScopedMixin, Base):
    __tablename__ = "retrain_requests"
    __table_args__ = (
        CheckConstraint("status IN ('Open', 'Acknowledged')", name="ck_retrain_requests_status"),
        CheckConstraint("CASE WHEN status = 'Acknowledged' THEN acknowledged_at IS NOT NULL AND acknowledgement IS NOT NULL "
                        "ELSE TRUE END", name="ck_retrain_requests_acknowledged"),
    )

    request_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    model: Mapped[str] = mapped_column(String(150), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    new_outcomes: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence: Mapped[Any] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default=OPEN, server_default=OPEN)
    acknowledged_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    acknowledgement: Mapped[Optional[str]] = mapped_column(Text)
