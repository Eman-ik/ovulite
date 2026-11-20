"""Every change of an animal's status (SRS FR2.27, migration 038): what it became, from when, why, and who said so.

The animal row holds the current status; this table keeps each change, so a status set by mistake and put back leaves
its trace. An animal is a donor, a recipient or a sire (`animal_kind`), named by its own key (`animal_id`).
"""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.mixins import ANIMAL_STATUSES, OrganizationScopedMixin

ANIMAL_KINDS = ("donor", "recipient", "sire")


class AnimalStatusChange(OrganizationScopedMixin, Base):
    __tablename__ = "animal_status_changes"

    change_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    animal_kind: Mapped[str] = mapped_column(String(10), nullable=False)
    animal_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    status_date: Mapped[Optional[date]] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    changed_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (
        CheckConstraint("animal_kind IN ('donor', 'recipient', 'sire')", name="ck_animal_status_changes_kind"),
        CheckConstraint("status IN (" + ", ".join(f"'{s}'" for s in ANIMAL_STATUSES) + ")",
                        name="ck_animal_status_changes_status"),
    )
