from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, ForeignKey, Index, JSON, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from app.models.mixins import OrganizationScopedMixin


class IntakeBatch(OrganizationScopedMixin, Base):
    __tablename__ = "intake_batches"
    batch_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    filename: Mapped[str] = mapped_column(String(200))
    raw_csv: Mapped[str] = mapped_column(Text)
    checksum: Mapped[str] = mapped_column(String(64))
    source_type: Mapped[str] = mapped_column(String(40))
    source_reference: Mapped[str] = mapped_column(String(1000))
    mapping: Mapped[dict] = mapped_column(JSON)
    report: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="preview")
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # SRS FR2.35 (migration 042): a file already imported is imported again only when the user confirms it, and the
    # new batch names the one it repeats. One open preview per file remains (correcting its mapping reuses it).
    repeat_of: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("intake_batches.batch_id"))
    __table_args__ = (Index("uq_intake_open_preview", "organization_id", "checksum", unique=True,
                            postgresql_where=text("status = 'preview'"), sqlite_where=text("status = 'preview'")),
                      Index("ix_intake_org_checksum", "organization_id", "checksum"))


class TransferProvenance(OrganizationScopedMixin, Base):
    __tablename__ = "transfer_provenance"
    provenance_id: Mapped[int] = mapped_column(primary_key=True)
    transfer_id: Mapped[int] = mapped_column(ForeignKey("et_transfers.transfer_id"), unique=True)
    batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("intake_batches.batch_id"), index=True)
    source_row: Mapped[int] = mapped_column()
    source_type: Mapped[str] = mapped_column(String(40))
    # Synthetic data stays in the import's staging, never in the records (SRS FR7.26, migration 037).
    __table_args__ = (CheckConstraint("source_type <> 'synthetic_demo'", name="ck_transfer_provenance_not_synthetic"),)
