from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import VoidableMixin, OrganizationScopedMixin, VersionedMixin

if TYPE_CHECKING:
    from app.models.client import Client
    from app.models.laboratory import Laboratory
    from app.models.embryo import Embryo
    from app.models.prediction import Prediction
    from app.models.protocol import Protocol
    from app.models.protocol_log import ProtocolLog
    from app.models.recipient import Recipient
    from app.models.technician import Technician
    from app.models.calving_record import CalvingRecord
    from app.models.pregnancy_check import PregnancyCheck
    from app.models.recipient_evaluation import RecipientEvaluation
    from app.models.synchronization_enrollment import SynchronizationEnrollment


class ETTransfer(OrganizationScopedMixin, VoidableMixin, VersionedMixin, Base):
    __tablename__ = "et_transfers"

    transfer_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    et_number: Mapped[Optional[int]] = mapped_column(Integer)
    lab: Mapped[Optional[str]] = mapped_column(String(50))
    satellite: Mapped[Optional[str]] = mapped_column(String(50))
    customer_id: Mapped[Optional[str]] = mapped_column(String(50))
    et_date: Mapped[date] = mapped_column(Date, nullable=False)
    # Kept as the imported source record. New writes set laboratory_id;
    # see app/models/laboratory.py.
    farm_location: Mapped[Optional[str]] = mapped_column(String(200))
    # SRS FR2.33 (migration 046): the farm, from the farms register; `farm_location` stays the text as written.
    farm_id: Mapped[Optional[int]] = mapped_column(ForeignKey("laboratories.laboratory_id"), index=True)
    farm: Mapped[Optional["Laboratory"]] = relationship(foreign_keys=[farm_id])
    # The client the transfer was done for (migration 023). Not customer_id: that is the register's customer
    # column, a different field, kept as recorded.
    client_id: Mapped[Optional[int]] = mapped_column(ForeignKey("clients.client_id"), index=True)
    # The order line this transfer serves (migration 025); one line at most (FR2.55).
    order_line_id: Mapped[Optional[int]] = mapped_column(ForeignKey("client_order_lines.line_id"), index=True)
    laboratory_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("laboratories.laboratory_id"), index=True
    )

    # Recipient
    recipient_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("recipients.recipient_id")
    )
    bc_score: Mapped[Optional[Decimal]] = mapped_column(Numeric(4, 2))

    # CL (Corpus Luteum) data
    cl_side: Mapped[Optional[str]] = mapped_column(String(10))
    cl_measure_mm: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))  # 0.01 mm since migration 020

    # Synchronization
    protocol_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("protocols.protocol_id")
    )
    heat_observed: Mapped[Optional[bool]] = mapped_column(Boolean)
    heat_day: Mapped[Optional[int]] = mapped_column(Integer)
    # SRS FR4.27 (migration 039): the observed estrus date; required for a transfer on a natural-heat protocol.
    estrus_date: Mapped[Optional[date]] = mapped_column(Date)

    # Embryo
    embryo_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("embryos.embryo_id")
    )

    # Staff
    technician_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("technicians.technician_id")
    )
    assistant_name: Mapped[Optional[str]] = mapped_column(String(100))
    # SRS FR4.3 (migration 047): optional details of the transfer itself.
    transfer_side: Mapped[Optional[str]] = mapped_column(String(10))
    transfer_location: Mapped[Optional[str]] = mapped_column(String(100))
    transfer_difficulty: Mapped[Optional[str]] = mapped_column(String(100))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    # Outcome (POST-TRANSFER — leakage risk!)
    pc1_date: Mapped[Optional[date]] = mapped_column(Date)
    pc1_result: Mapped[Optional[str]] = mapped_column(String(20))
    pc2_date: Mapped[Optional[date]] = mapped_column(Date)
    pc2_result: Mapped[Optional[str]] = mapped_column(String(20))
    fetal_sexing: Mapped[Optional[str]] = mapped_column(String(20))
    days_in_pregnancy: Mapped[Optional[int]] = mapped_column(Integer)
    # The recipient could not be checked (sold, died, moved): left out of every rate, counted on its own (FR4.20,
    # FR7.23; migration 033). Cleared only by an administrator's correction with a reason (FR2.46).
    follow_up_lost_on: Mapped[Optional[date]] = mapped_column(Date)
    follow_up_lost_reason: Mapped[Optional[str]] = mapped_column(String(10))
    follow_up_lost_note: Mapped[Optional[str]] = mapped_column(Text)
    follow_up_lost_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    # Why the transfer went ahead to a recipient whose latest evaluation said Not Recommended (FR4.18, migration 035).
    eligibility_override_reason: Mapped[Optional[str]] = mapped_column(Text)

    # Metadata
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    laboratory: Mapped[Optional["Laboratory"]] = relationship(back_populates="transfers",
                                                              foreign_keys="ETTransfer.laboratory_id")
    client: Mapped[Optional["Client"]] = relationship(back_populates="transfers")
    recipient: Mapped[Optional["Recipient"]] = relationship(
        back_populates="transfers"
    )
    protocol: Mapped[Optional["Protocol"]] = relationship(
        back_populates="transfers"
    )
    embryo: Mapped[Optional["Embryo"]] = relationship(back_populates="transfers")
    technician: Mapped[Optional["Technician"]] = relationship(
        back_populates="transfers"
    )
    predictions: Mapped[list["Prediction"]] = relationship(
        back_populates="transfer"
    )
    protocol_logs: Mapped[list["ProtocolLog"]] = relationship(
        back_populates="transfer"
    )
    pregnancy_checks: Mapped[list["PregnancyCheck"]] = relationship(
        back_populates="transfer",
        cascade="all, delete-orphan",
        order_by="PregnancyCheck.check_date",
    )
    # One-to-one: a transfer calves at most once (see CalvingRecord).
    calving_record: Mapped[Optional["CalvingRecord"]] = relationship(
        back_populates="transfer", cascade="all, delete-orphan", uselist=False
    )
    evaluations: Mapped[list["RecipientEvaluation"]] = relationship(
        back_populates="transfer"
    )
    enrollments: Mapped[list["SynchronizationEnrollment"]] = relationship(
        back_populates="transfer"
    )

    __table_args__ = (
        CheckConstraint("transfer_side IS NULL OR transfer_side IN ('Left', 'Right')",
                        name="ck_et_transfers_transfer_side"),
        CheckConstraint(
            "pc1_result IN ('Pregnant', 'Open', 'Recheck') OR pc1_result IS NULL",
            name="ck_et_transfers_pc1_result",
        ),
        CheckConstraint("follow_up_lost_reason IN ('Sold', 'Died', 'Moved', 'Other', 'Failed')",  # Failed: DEC-186
                        name="ck_et_transfers_follow_up_reason"),
        CheckConstraint("(follow_up_lost_on IS NULL) = (follow_up_lost_reason IS NULL)",
                        name="ck_et_transfers_follow_up_both"),
    )
