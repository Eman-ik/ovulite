"""A client of the programme: the farm owner or buyer a transfer is done for (schema proposal change 4, migration 023,
DEC-94; SRS FR2.51).

The register names 35 clients, 28 of them on 592 transfers. Names are kept as recorded and are not unique: six
clients may be another client under a different name ("ambiguous_client" review flags), and they stay separate rows
until the review answers are applied (PLAN 5.4). A client is not the register's *customer* column
(``et_transfers.customer_id``), which is a different field and keeps its own value.

Contact details are personal data: only administrators read them (DATA_PROTECTION.md).
"""
from datetime import date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, Date, ForeignKey, String, Text, UniqueConstraint, false, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import OrganizationScopedMixin, VersionedMixin

if TYPE_CHECKING:
    from app.models.et_transfer import ETTransfer
    from app.models.laboratory import Laboratory


class Client(OrganizationScopedMixin, VersionedMixin, Base):
    __tablename__ = "clients"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_clients_org_code"),
                      UniqueConstraint("organization_id", "source_code", name="uq_clients_org_source_code"))

    client_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # CL-1, CL-2 ... in the order clients were made; never empty, given by the server (migration 060, DEC-171,
    # app/services/client_codes.py). source_code is the dataset's own id (CL-AQ ...), which the importer finds a client by.
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    source_code: Mapped[Optional[str]] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    also_recorded_as: Mapped[Optional[str]] = mapped_column(Text)
    contact_name: Mapped[Optional[str]] = mapped_column(String(200))
    contact_phone: Mapped[Optional[str]] = mapped_column(String(50))
    contact_email: Mapped[Optional[str]] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    notes: Mapped[Optional[str]] = mapped_column(Text)
    # SRS FR10.13 (migration 051): consent to research use, recorded before any anonymised export includes them.
    research_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    research_consent_on: Mapped[Optional[date]] = mapped_column(Date)
    research_consent_note: Mapped[Optional[str]] = mapped_column(Text)
    research_consent_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    transfers: Mapped[list["ETTransfer"]] = relationship(back_populates="client")
    farms: Mapped[list["Laboratory"]] = relationship(back_populates="client")
