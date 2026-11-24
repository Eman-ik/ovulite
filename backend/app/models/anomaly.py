from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin


class Anomaly(OrganizationScopedMixin, Base):
    """A QC alert a person has acted on (SRS FR8.6, §3.12.10; migration 031): Acknowledged, then Resolved.

    Open alerts are computed on every request and not stored (app/services/qc_alerts.py), so a new run replaces
    exactly the Open ones.
    """

    __tablename__ = "anomalies"
    __table_args__ = (
        UniqueConstraint("organization_id", "fingerprint", name="uq_anomalies_organization_fingerprint"),
        CheckConstraint("status IN ('Acknowledged', 'Resolved')", name="ck_anomalies_status"),
        CheckConstraint("status <> 'Resolved' OR (resolved_at IS NOT NULL AND resolution IS NOT NULL)",
                        name="ck_anomalies_resolved"),
    )

    anomaly_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    anomaly_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_type: Mapped[Optional[str]] = mapped_column(String(50))
    entity_id: Mapped[Optional[str]] = mapped_column(String(100))
    severity: Mapped[Optional[str]] = mapped_column(String(20))
    description: Mapped[Optional[str]] = mapped_column(Text)
    metric_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4))
    baseline_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4))
    detected_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # What was detected and where (alert type, entity, metric, period): the same finding in the next run matches.
    fingerprint: Mapped[str] = mapped_column(String(300), nullable=False)
    metric: Mapped[Optional[str]] = mapped_column(String(100))
    period: Mapped[Optional[str]] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(15), nullable=False, default="Acknowledged",
                                        server_default="Acknowledged")
    run_key: Mapped[Optional[str]] = mapped_column(String(20))  # the run that found it (FR8.7, migration 053)
    snapshot: Mapped[Optional[Any]] = mapped_column(JSON)  # the alert as the run reported it
    assigned_to_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    acknowledged_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), nullable=False)
    acknowledged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                      server_default=func.now())
    acknowledgement_note: Mapped[Optional[str]] = mapped_column(Text)
    resolved_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    resolution: Mapped[Optional[str]] = mapped_column(Text)
