"""A matching recommendation: the recipients ranked for an embryo, and what a person chose (SRS FR11.4 to FR11.11; migration 056).

The ranking is kept as it was shown (each pair's inputs, estimate, reasons, what was missing), with the model that made it. The
choice is kept beside it, the one that differs from the recommendation too, with its reason. Choosing records no transfer and
no plan (FR11.10): the transfer is recorded through FR4.3. The rules are in ``app/services/matching.py``.
"""
from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import JSON, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin

STATES = ("Suggested", "Approved", "Overridden", "Declined")


class MatchRecommendation(OrganizationScopedMixin, Base):
    __tablename__ = "match_recommendations"
    __table_args__ = (
        CheckConstraint("status IN ('Suggested', 'Approved', 'Overridden', 'Declined')", name="ck_match_recommendations_status"),
        # A decision names who and when; a recipient is chosen unless it is declined; a choice that differs has its reason.
        CheckConstraint("CASE WHEN status = 'Suggested' THEN decided_at IS NULL AND chosen_recipient_id IS NULL "
                        "WHEN status = 'Approved' THEN decided_at IS NOT NULL AND chosen_recipient_id IS NOT NULL "
                        "WHEN status = 'Overridden' THEN decided_at IS NOT NULL AND chosen_recipient_id IS NOT NULL AND choice_reason IS NOT NULL "
                        "ELSE decided_at IS NOT NULL AND chosen_recipient_id IS NULL AND choice_reason IS NOT NULL END",
                        name="ck_match_recommendations_decision"),
    )

    recommendation_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    embryo_id: Mapped[int] = mapped_column(ForeignKey("embryos.embryo_id"), nullable=False, index=True)
    planned_for: Mapped[date] = mapped_column(Date, nullable=False)
    filters: Mapped[Any] = mapped_column(JSON, nullable=False)
    pool_size: Mapped[int] = mapped_column(Integer, nullable=False)
    left_out: Mapped[Any] = mapped_column(JSON, nullable=False)  # who was not eligible or not estimated, and why
    ranked: Mapped[Any] = mapped_column(JSON, nullable=False)    # the shortlist as shown, best first
    statement: Mapped[str] = mapped_column(Text, nullable=False)  # what the model's own test says (AIG-8)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version: Mapped[Optional[str]] = mapped_column(String(50))
    model_sha256: Mapped[Optional[str]] = mapped_column(String(64))
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    status: Mapped[str] = mapped_column(String(12), nullable=False, default="Suggested", server_default="Suggested")
    chosen_recipient_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recipients.recipient_id"))
    chosen_rank: Mapped[Optional[int]] = mapped_column(Integer)  # null when she was not on the shortlist
    choice_reason: Mapped[Optional[str]] = mapped_column(Text)
    decided_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
