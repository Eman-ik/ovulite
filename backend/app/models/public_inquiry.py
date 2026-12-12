"""A visitor's question from the public results page (SRS FR1.25; migration 055, DEC-150).

A visitor has no account: they leave their name, email, phone number and question, and an administrator answers by
WhatsApp or email and marks it handled. Audited (FR10.3).

Since migration 060 (owner, 10 December; DEC-171) a message is a lead: the visitor names their farm (required for new
messages; older ones have none), and may say where it is, which animals they keep, the breed and the service they want and
how many pregnancies. An administrator may make a client from it (``client_id``); nothing else changes a record.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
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
    farm: Mapped[Optional[str]] = mapped_column(String(120))
    city: Mapped[Optional[str]] = mapped_column(String(80))
    animals: Mapped[Optional[str]] = mapped_column(String(10))  # Recipients, Donors, Both, None
    animal_count: Mapped[Optional[int]] = mapped_column(Integer)
    breed: Mapped[Optional[str]] = mapped_column(String(80))
    service: Mapped[Optional[str]] = mapped_column(String(20))
    pregnancies_wanted: Mapped[Optional[int]] = mapped_column(Integer)
    client_id: Mapped[Optional[int]] = mapped_column(ForeignKey("clients.client_id", name="fk_public_inquiries_client"))
    # DEC-183 (migration 066): New, Contacted, Client (set only by Make client), Declined (with its reason).
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="New", server_default="New")
    decline_reason: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    handled_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    handled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("status IN ('New', 'Contacted', 'Client', 'Declined')", name="ck_public_inquiries_status"),
        CheckConstraint("status <> 'Declined' OR decline_reason IS NOT NULL", name="ck_public_inquiries_declined"),
        CheckConstraint("status <> 'Client' OR client_id IS NOT NULL", name="ck_public_inquiries_client"),
        CheckConstraint("animals IS NULL OR animals IN ('Recipients', 'Donors', 'Both', 'None')", name="ck_public_inquiries_animals"),
        CheckConstraint("service IS NULL OR service IN ('Embryo transfer', 'IVF', 'Insemination', 'Not sure')",
                        name="ck_public_inquiries_service"),
        CheckConstraint("(animal_count IS NULL OR animal_count BETWEEN 0 AND 100000) AND "
                        "(pregnancies_wanted IS NULL OR pregnancies_wanted BETWEEN 1 AND 10000)", name="ck_public_inquiries_counts"),
    )
