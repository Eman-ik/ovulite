"""Artificial insemination (migration 024, PLAN step 3.2; SRS FR4.30 to FR4.36).

A cycle is one cow's insemination protocol: its treatment steps, the follicle check, the decision taken, and, when she
was inseminated, the insemination itself (date, time, sire and semen, straw batch, technician). Its pregnancy result is
in ``insemination_checks``. Inseminations are never counted in embryo-transfer rates.

Decisions (BR4.30): Inseminated, Not inseminated (with a reason, for example a small follicle), Protocol stopped,
Natural breeding observed, or Not recorded for an imported cycle whose sheet records none. No cycle counts as an
insemination unless one is recorded (FR4.36).
"""
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import OrganizationScopedMixin
from app.services import semen

if TYPE_CHECKING:
    from app.models.client import Client
    from app.models.laboratory import Laboratory

DECISIONS = ("Inseminated", "Not inseminated", "Protocol stopped", "Natural breeding observed", "Not recorded")
CHECK_RESULTS = ("Pregnant", "Open", "Recheck", "Lost")


class InseminationCycle(OrganizationScopedMixin, Base):
    __tablename__ = "insemination_cycles"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_insemination_cycles_org_code"),
        CheckConstraint("decision IN ('Inseminated', 'Not inseminated', 'Protocol stopped', "
                        "'Natural breeding observed', 'Not recorded')", name="ck_insemination_cycles_decision"),
        # An insemination has a date; a cycle that was not inseminated has none.
        CheckConstraint("(decision = 'Inseminated') = (insemination_date IS NOT NULL)",
                        name="ck_insemination_cycles_date_matches_decision"),
        CheckConstraint("follicle_side IS NULL OR follicle_side IN ('Left', 'Right')",
                        name="ck_insemination_cycles_follicle_side"),
        CheckConstraint("semen_type IS NULL OR semen_type IN ('Conventional', 'Sexed')",
                        name="ck_insemination_cycles_semen_type"),
        CheckConstraint(semen.SQL_VALUES, name="ck_insemination_cycles_sorted_sex"),
        CheckConstraint(semen.SQL_MATCHES, name="ck_insemination_cycles_sorted_sex_semen"),
    )

    cycle_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # The dataset's id (AI-...), unique in the organization when set.
    code: Mapped[Optional[str]] = mapped_column(String(50))
    animal_tag: Mapped[str] = mapped_column(String(100), nullable=False)
    # The recipient record, where the cow is one; the safety rule of FR4.35 (PLAN 5.4) reads it.
    recipient_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recipients.recipient_id"), index=True)
    client_id: Mapped[Optional[int]] = mapped_column(ForeignKey("clients.client_id"), index=True)
    # The order line this insemination serves (migration 025); one line at most (FR2.55).
    order_line_id: Mapped[Optional[int]] = mapped_column(ForeignKey("client_order_lines.line_id"), index=True)
    laboratory_id: Mapped[Optional[int]] = mapped_column(ForeignKey("laboratories.laboratory_id"), index=True)
    # SRS FR2.33 (migration 046): the farm, from the farms register (an imported cycle takes its recipient's).
    farm_id: Mapped[Optional[int]] = mapped_column(ForeignKey("laboratories.laboratory_id"), index=True)
    farm: Mapped[Optional["Laboratory"]] = relationship(foreign_keys=[farm_id])
    protocol_id: Mapped[Optional[int]] = mapped_column(ForeignKey("protocols.protocol_id"))
    protocol_start_date: Mapped[Optional[date]] = mapped_column(Date)

    follicle_check_date: Mapped[Optional[date]] = mapped_column(Date)
    follicle_side: Mapped[Optional[str]] = mapped_column(String(10))
    follicle_size_mm: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    follicle_finding_recorded: Mapped[Optional[str]] = mapped_column(String(100))

    decision: Mapped[str] = mapped_column(String(30), nullable=False, default="Not recorded",
                                          server_default="Not recorded")
    decision_reason: Mapped[Optional[str]] = mapped_column(Text)

    insemination_date: Mapped[Optional[date]] = mapped_column(Date)
    insemination_time: Mapped[Optional[str]] = mapped_column(String(5))  # HH:MM
    sire_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sires.sire_id"))
    sire_recorded: Mapped[Optional[str]] = mapped_column(String(100))
    semen_type: Mapped[Optional[str]] = mapped_column(String(20))
    # SRS DR-7 (migration 047): Female or Male for sexed semen, Not sorted for conventional; empty if not recorded.
    sorted_sex: Mapped[Optional[str]] = mapped_column(String(12))
    straw_batch: Mapped[Optional[str]] = mapped_column(String(100))
    technician_id: Mapped[Optional[int]] = mapped_column(ForeignKey("technicians.technician_id"))
    technician_recorded: Mapped[Optional[str]] = mapped_column(String(100))

    body_weight_kg: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 1))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    source_reference: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    client: Mapped[Optional["Client"]] = relationship()
    treatments: Mapped[list["InseminationTreatment"]] = relationship(
        back_populates="cycle", order_by="InseminationTreatment.step", cascade="all, delete-orphan",
        passive_deletes=True)
    checks: Mapped[list["InseminationCheck"]] = relationship(
        back_populates="cycle", cascade="all, delete-orphan", passive_deletes=True)


class InseminationTreatment(OrganizationScopedMixin, Base):
    """One treatment step of a cycle's protocol, as given."""

    __tablename__ = "insemination_treatments"
    __table_args__ = (UniqueConstraint("cycle_id", "step", name="uq_insemination_treatments_step"),)

    treatment_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cycle_id: Mapped[int] = mapped_column(
        ForeignKey("insemination_cycles.cycle_id", ondelete="CASCADE"), nullable=False, index=True)
    step: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # SRS FR4.33 (migration 039): the protocol template's step this treatment carries out, when it follows one.
    protocol_step_id: Mapped[Optional[int]] = mapped_column(ForeignKey("protocol_steps.step_id"))
    treatment_date: Mapped[date] = mapped_column(Date, nullable=False)
    treatment_time: Mapped[Optional[str]] = mapped_column(String(5))
    treatment_recorded: Mapped[str] = mapped_column(String(100), nullable=False)

    cycle: Mapped["InseminationCycle"] = relationship(back_populates="treatments")


class InseminationCheck(OrganizationScopedMixin, Base):
    """A pregnancy check of an insemination. Like a transfer's: "Open" means not pregnant. Without a recorded date the
    date stays empty; none is estimated."""

    __tablename__ = "insemination_checks"
    __table_args__ = (
        UniqueConstraint("cycle_id", "check_date", name="uq_insemination_checks_date"),
        CheckConstraint("result IN ('Pregnant', 'Open', 'Recheck', 'Lost')", name="ck_insemination_checks_result"),
    )

    check_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cycle_id: Mapped[int] = mapped_column(
        ForeignKey("insemination_cycles.cycle_id", ondelete="CASCADE"), nullable=False, index=True)
    check_date: Mapped[Optional[date]] = mapped_column(Date)
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    result_recorded: Mapped[Optional[str]] = mapped_column(String(100))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    cycle: Mapped["InseminationCycle"] = relationship(back_populates="checks")
