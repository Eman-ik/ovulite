from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, JSON, Numeric, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import OrganizationScopedMixin

if TYPE_CHECKING:
    from app.models.et_transfer import ETTransfer


# States (SRS §3.12.12, migration 031): only Used and Resolved predictions count in monitoring (FR5.20, FR5.21).
EXPLORATORY, USED, RETROSPECTIVE, RESOLVED = "Exploratory", "Used", "Retrospective", "Resolved"


class Prediction(OrganizationScopedMixin, Base):
    __tablename__ = "predictions"
    __table_args__ = (
        # A used prediction belongs to a transfer and was made before its outcome was known (FR5.20, FR5.21).
        CheckConstraint("NOT selected_for_case OR (transfer_id IS NOT NULL AND NOT is_retrospective)",
                        name="ck_predictions_used"),
        # At most one prediction per transfer is the one that counts (FR5.21).
        Index("uq_predictions_one_used_per_transfer", "transfer_id", unique=True,
              postgresql_where=text("selected_for_case"), sqlite_where=text("selected_for_case")),
    )

    prediction_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    transfer_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("et_transfers.transfer_id")
    )
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version: Mapped[Optional[str]] = mapped_column(String(50))
    # SRS AIG-5 (migration 047): the SHA-256 of the model file that made it; null for earlier predictions.
    model_sha256: Mapped[Optional[str]] = mapped_column(String(64))
    probability: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    confidence_lower: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    confidence_upper: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    risk_band: Mapped[Optional[str]] = mapped_column(String(20))
    shap_json: Mapped[Optional[Any]] = mapped_column(JSON)
    feature_snapshot: Mapped[Optional[Any]] = mapped_column(JSON)
    feature_schema_version: Mapped[Optional[str]] = mapped_column(String(50))
    request_id: Mapped[Optional[str]] = mapped_column(String(50), unique=True, index=True)
    uncertainty_level: Mapped[Optional[str]] = mapped_column(String(20))
    is_ood: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ood_reasons: Mapped[Optional[Any]] = mapped_column(JSON)
    similar_cases: Mapped[Optional[Any]] = mapped_column(JSON)
    plain_language_summary: Mapped[Optional[str]] = mapped_column(Text)
    selected_for_case: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    actual_outcome: Mapped[Optional[str]] = mapped_column(String(20))
    actual_outcome_recorded_at: Mapped[Optional[datetime]] = mapped_column()
    predicted_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Made after the transfer's outcome was recorded: never counts in monitoring (FR5.20, migration 031).
    is_retrospective: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # selected_for_case is the SRS's "used": who marked it, and when (FR5.21).
    used_marked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    used_marked_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))

    # Relationships
    transfer: Mapped[Optional["ETTransfer"]] = relationship(
        back_populates="predictions"
    )

    @property
    def state(self) -> str:
        """Exploratory, Used, Retrospective or Resolved (SRS §3.12.12)."""
        if self.is_retrospective:
            return RETROSPECTIVE
        if self.selected_for_case:
            return RESOLVED if self.actual_outcome else USED
        return EXPLORATORY

    @property
    def counts_in_monitoring(self) -> bool:
        # An estimate by a demonstration's model says nothing about the served one (DEC-157).
        return self.state in (USED, RESOLVED) and not (self.model_name or "").startswith("Demonstration: ")
