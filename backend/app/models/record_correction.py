"""A correction to a recorded value: which field, what it was, what it became, why, who and when.

SRS FR2.46 (migration 027, DEC-99). Changing a recorded outcome, a date, an animal link or the ET number of a clinical
record needs a reason (``app/services/corrections.py``); each changed field is kept here with its old and new values.
The system-wide audit trail (``audit_events``) keeps field names only, never values, because people who may not see
the record read it; these rows are read only by those who may read the record itself (``GET /corrections/``, the case
timeline). Nothing in the application updates or deletes a row here.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import OrganizationScopedMixin


class RecordCorrection(OrganizationScopedMixin, Base):
    __tablename__ = "record_corrections"

    correction_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # The record corrected, named as in the audit trail ("et_transfer", "pregnancy_check", ...).
    record_type: Mapped[str] = mapped_column(String(40), nullable=False)
    record_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # The case it belongs to, when it belongs to one: the transfer itself, or the transfer of a check, calving, etc.
    transfer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("et_transfers.transfer_id"), index=True)
    field: Mapped[str] = mapped_column(String(60), nullable=False)
    # As text: an ISO date, a number, a result word, or a linked record's id. NULL when the field was or became empty.
    old_value: Mapped[Optional[str]] = mapped_column(Text)
    new_value: Mapped[Optional[str]] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    corrected_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    corrected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        Index("ix_record_corrections_record", "organization_id", "record_type", "record_id"),
    )
