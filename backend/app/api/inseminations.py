"""Artificial insemination (SRS FR4.30–FR4.36, FR7.29; PLAN 5.4, built for the core features, DEC-106).

A cycle records the cow, the client where known, the protocol and its treatment steps, the follicle check and the
decision taken; an inseminated cycle records the date and time, sire, semen type, straw batch and technician, then its
pregnancy checks. Kept apart from embryo transfer: its rate never enters an ET count or rate (FR7.29). A cow that may
be pregnant, from a transfer or an insemination, is not inseminated (FR4.35, app/services/recipient_availability.py).
"""
from datetime import date, datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.orm import Session, selectinload

from app.auth.dependencies import ET_WRITE_ROLES, require_role
from app.database import get_db
from app.models.client import Client
from app.models.insemination_calving import InseminationCalving
from app.models.laboratory import Laboratory
from app.schemas.rules import TIME_OF_DAY
from app.services import semen
from app.services.semen import SortedSex
from app.models.protocol import Protocol
from app.models.protocol_step import ProtocolStep
from app.models.insemination import InseminationCheck, InseminationCycle, InseminationTreatment
from app.models.recipient import Recipient
from app.models.sire import Sire
from app.models.technician import Technician
from app.models.user import User
from app.services import protocol_rules
from app.services.record_dates import check_record_date
from app.services.recipient_availability import recipient_availability

router = APIRouter()

CHECK_DUE_DAYS = 30        # a check is due from 30 days after the insemination
CHECK_OVERDUE_DAYS = 45    # and overdue after 45 with no result (FR4.21, FR4.34)
RECHECK_OVERDUE_DAYS = 21  # an unresolved Recheck is overdue after 21 days (FR4.21's default)
FEWEST_RESULTS = 20        # below this, the screen says there are too few to state a rate (FR7.29)

Decision = Literal["Inseminated", "Not inseminated", "Protocol stopped", "Natural breeding observed"]
READ_ROLES = ET_WRITE_ROLES


class TreatmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    treatment_date: date
    treatment_time: Optional[str] = Field(None, pattern=TIME_OF_DAY)
    treatment: str = Field(min_length=1, max_length=100)


class CycleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    recipient_id: int
    client_id: Optional[int] = None
    # SRS FR4.30 (Phase 4c): the farm, from the farms register; the recipient's when not given (migration 046).
    farm_id: Optional[int] = None
    protocol_id: Optional[int] = None
    protocol_start_date: Optional[date] = None
    treatments: list[TreatmentIn] = Field(default_factory=list, max_length=20)
    follicle_check_date: Optional[date] = None
    follicle_side: Optional[Literal["Left", "Right"]] = None
    follicle_size_mm: Optional[float] = Field(None, ge=0, le=60)
    follicle_finding: Optional[str] = Field(None, max_length=100)
    # "Not recorded" starts a cycle that runs its protocol: its steps go on the worklist until the decision (FR4.33).
    decision: Decision | Literal["Not recorded"]
    decision_reason: Optional[str] = Field(None, max_length=2000)
    insemination_date: Optional[date] = None
    insemination_time: Optional[str] = Field(None, pattern=TIME_OF_DAY)
    sire_id: Optional[int] = None
    semen_type: Optional[Literal["Conventional", "Sexed"]] = None
    sorted_sex: Optional[SortedSex] = None  # SRS FR4.31, DR-7 (migration 047)
    straw_batch: Optional[str] = Field(None, max_length=100)
    technician_id: Optional[int] = None
    notes: Optional[str] = Field(None, max_length=5000)
    # DEC-181: the order line the insemination serves, when it is recorded from the order's start.
    order_line_id: Optional[int] = None

    @model_validator(mode="after")
    def _sorted_sex(self):
        semen.check(self.semen_type, self.sorted_sex)  # FR4.31, DR-7
        return self

    @model_validator(mode="after")
    def _protocol(self):
        if self.protocol_id is not None and self.protocol_start_date is None:
            raise ValueError("A cycle on a protocol needs the protocol's start date (SRS FR4.33)")
        if self.decision == "Not recorded" and self.protocol_id is None:
            raise ValueError("A cycle without its decision is one still running its protocol: name the protocol")
        return self

    @field_validator("protocol_start_date", "follicle_check_date", "insemination_date")
    @classmethod
    def _dates(cls, value):
        return check_record_date(value, "The date")

    @model_validator(mode="after")
    def _decision(self):
        if self.decision == "Inseminated" and self.insemination_date is None:
            raise ValueError("An insemination needs its date")
        if self.decision != "Inseminated" and self.insemination_date is not None:
            raise ValueError("Only an inseminated cycle has an insemination date")
        if self.decision == "Not inseminated" and not (self.decision_reason or "").strip():
            raise ValueError("Say why the cow was not inseminated (for example, a small follicle)")
        return self


class CheckCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    check_date: date
    result: Literal["Pregnant", "Open", "Recheck", "Lost"]
    notes: Optional[str] = Field(None, max_length=2000)

    @field_validator("check_date")
    @classmethod
    def _date(cls, value):
        return check_record_date(value, "The check date")


class CheckOut(BaseModel):
    check_id: int
    check_date: Optional[date]
    result: str
    notes: Optional[str] = None


class TreatmentOut(BaseModel):
    step: int
    treatment_date: date
    treatment_time: Optional[str] = None
    treatment: str
    protocol_step_id: Optional[int] = None  # the template step it carried out (FR4.33)


class ScheduleStepOut(BaseModel):
    """A template step of the cycle's protocol, from its start date (FR4.33; app/services/protocol_rules.py)."""
    step_id: int
    step_name: str
    day_offset: int
    due_date: date
    days_from_today: int
    state: str
    done_on: Optional[date] = None
    treatment: Optional[str] = None


class StepRecord(BaseModel):
    """A treatment given during the cycle: a step of its protocol, or one the protocol does not name."""
    model_config = ConfigDict(extra="forbid")
    protocol_step_id: Optional[int] = None
    treatment_date: date
    treatment_time: Optional[str] = Field(None, pattern=TIME_OF_DAY)
    treatment: Optional[str] = Field(None, max_length=100)

    @field_validator("treatment_date")
    @classmethod
    def _date(cls, value):
        return check_record_date(value, "The treatment date")


class DecisionIn(BaseModel):
    """The decision that ends a running cycle (FR4.33), by the same rules as a cycle recorded whole."""
    model_config = ConfigDict(extra="forbid")
    decision: Decision
    decision_reason: Optional[str] = Field(None, max_length=2000)
    insemination_date: Optional[date] = None
    insemination_time: Optional[str] = Field(None, pattern=TIME_OF_DAY)
    sire_id: Optional[int] = None
    semen_type: Optional[Literal["Conventional", "Sexed"]] = None
    sorted_sex: Optional[SortedSex] = None  # SRS FR4.31, DR-7 (migration 047)
    straw_batch: Optional[str] = Field(None, max_length=100)
    technician_id: Optional[int] = None

    @field_validator("insemination_date")
    @classmethod
    def _date(cls, value):
        return check_record_date(value, "The insemination date")

    @model_validator(mode="after")
    def _sorted_sex(self):
        semen.check(self.semen_type, self.sorted_sex)  # FR4.31, DR-7
        return self

    @model_validator(mode="after")
    def _decision(self):
        if self.decision == "Inseminated" and self.insemination_date is None:
            raise ValueError("An insemination needs its date")
        if self.decision != "Inseminated" and self.insemination_date is not None:
            raise ValueError("Only an inseminated cycle has an insemination date")
        if self.decision == "Not inseminated" and not (self.decision_reason or "").strip():
            raise ValueError("Say why the cow was not inseminated (for example, a small follicle)")
        return self


class CycleOut(BaseModel):
    cycle_id: int
    code: Optional[str] = None
    animal_tag: str
    recipient_id: Optional[int] = None
    # SRS FR2.52 (Phase 4c): the client, linkable later; None is shown as "client not recorded".
    client_id: Optional[int] = None
    client: Optional[str] = None
    farm_id: Optional[int] = None
    farm: Optional[str] = None
    decision: str
    decision_reason: Optional[str] = None
    insemination_date: Optional[date] = None
    insemination_time: Optional[str] = None
    sire: Optional[str] = None
    semen_type: Optional[str] = None
    sorted_sex: Optional[str] = None
    straw_batch: Optional[str] = None
    technician: Optional[str] = None
    status: str
    days_since: Optional[int] = None
    due: bool = False
    overdue: bool = False
    created_at: Optional[datetime] = None


class CalvingIn(BaseModel):
    """SRS FR4.32 (Phase 4d): an insemination's calving or loss, by a transfer's rules (FR4.8, FR4.9)."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    outcome: Literal["Live Birth", "Stillbirth", "Abortion"]
    calving_date: Optional[date] = None
    recorded_as: Optional[str] = Field(None, max_length=200)
    calf_sex: Optional[Literal["Male", "Female", "Unknown"]] = None
    notes: Optional[str] = Field(None, max_length=5000)

    @field_validator("calving_date")
    @classmethod
    def _date(cls, value):
        return check_record_date(value, "The calving date")

    @model_validator(mode="after")
    def _dated_or_written(self):
        if self.calving_date is None and not (self.recorded_as or "").strip():
            raise ValueError("Give the date, or the outcome as it was written when no date was recorded")
        return self


class CalvingOut(BaseModel):
    calving_id: int
    outcome: str
    calving_date: Optional[date] = None
    date_basis: str
    recorded_as: Optional[str] = None
    calf_sex: Optional[str] = None
    gestation_days: Optional[int] = None
    notes: Optional[str] = None


class CycleDetail(CycleOut):
    protocol_id: Optional[int] = None
    protocol_name: Optional[str] = None
    calving: Optional[CalvingOut] = None  # SRS FR4.32 (Phase 4d)
    protocol_start_date: Optional[date] = None
    schedule: list[ScheduleStepOut] = []  # FR4.33: the protocol's steps, done or still to give
    follicle_check_date: Optional[date] = None
    follicle_side: Optional[str] = None
    follicle_size_mm: Optional[float] = None
    follicle_finding: Optional[str] = None
    notes: Optional[str] = None
    source_reference: Optional[str] = None
    treatments: list[TreatmentOut] = []
    checks: list[CheckOut] = []


class CycleList(BaseModel):
    items: list[CycleOut]
    total: int
    awaiting: int
    overdue: int


class RateOut(BaseModel):
    """FR7.29: pregnant ÷ inseminations with a result, with how many still have none. Never an ET figure."""
    inseminations: int
    with_result: int
    pregnant: int
    awaiting: int
    rate_pct: Optional[float] = None
    statement: str


def _sorted_checks(cycle: InseminationCycle) -> list[InseminationCheck]:
    return sorted(cycle.checks, key=lambda c: (c.check_date or date.min, c.check_id))


def _first_result(cycle: InseminationCycle) -> Optional[str]:
    """The pregnancy result the rate uses: the first check that says Pregnant or Open."""
    return next((c.result for c in _sorted_checks(cycle) if c.result in ("Pregnant", "Open")), None)


def _state(cycle: InseminationCycle, today: date) -> tuple[str, Optional[int], bool, bool]:
    """(status, days since the insemination, due, overdue)."""
    if cycle.decision != "Inseminated":
        return cycle.decision, None, False, False
    days = (today - cycle.insemination_date).days if cycle.insemination_date else None
    checks = _sorted_checks(cycle)
    if checks:
        last = checks[-1]
        if last.result == "Recheck":
            since = (today - last.check_date).days if last.check_date else 0
            return "Recheck", days, True, since > RECHECK_OVERDUE_DAYS
        return last.result, days, False, False
    if days is None:
        return "Awaiting check", None, False, False
    return "Awaiting check", days, days >= CHECK_DUE_DAYS, days > CHECK_OVERDUE_DAYS


def _names(db: Session, cycles: list[InseminationCycle]) -> dict:
    def lookup(model, key, label, ids):
        ids = {i for i in ids if i}
        return {getattr(r, key): getattr(r, label) for r in db.query(model).filter(getattr(model, key).in_(ids))} if ids else {}
    return {
        "client": lookup(Client, "client_id", "name", (c.client_id for c in cycles)),
        "sire": lookup(Sire, "sire_id", "name", (c.sire_id for c in cycles)),
        "technician": lookup(Technician, "technician_id", "name", (c.technician_id for c in cycles)),
        "farm": lookup(Laboratory, "laboratory_id", "name", (c.farm_id for c in cycles)),
    }


def _out(cycle: InseminationCycle, names: dict, today: date, model=CycleOut, **extra):
    state, days, due, overdue = _state(cycle, today)
    return model(
        cycle_id=cycle.cycle_id, code=cycle.code, animal_tag=cycle.animal_tag, recipient_id=cycle.recipient_id,
        client_id=cycle.client_id, client=names["client"].get(cycle.client_id), farm_id=cycle.farm_id,
        farm=names["farm"].get(cycle.farm_id), decision=cycle.decision, decision_reason=cycle.decision_reason,
        insemination_date=cycle.insemination_date, insemination_time=cycle.insemination_time,
        sire=names["sire"].get(cycle.sire_id) or cycle.sire_recorded, semen_type=cycle.semen_type, sorted_sex=cycle.sorted_sex,
        straw_batch=cycle.straw_batch, technician=names["technician"].get(cycle.technician_id) or cycle.technician_recorded,
        status=state, days_since=days, due=due, overdue=overdue, created_at=cycle.created_at, **extra)


def _owned(db: Session, user: User, cycle_id: int) -> InseminationCycle:
    cycle = (db.query(InseminationCycle).options(selectinload(InseminationCycle.checks),
                                                 selectinload(InseminationCycle.treatments))
             .filter(InseminationCycle.cycle_id == cycle_id,
                     InseminationCycle.organization_id == user.organization_id).first())
    if cycle is None:
        raise HTTPException(404, "Insemination cycle not found")
    return cycle


def _template(db: Session, cycle: InseminationCycle) -> list[ProtocolStep]:
    if cycle.protocol_id is None:
        return []
    return db.query(ProtocolStep).filter(ProtocolStep.protocol_id == cycle.protocol_id,
                                         ProtocolStep.organization_id == cycle.organization_id).all()


def _detail(db: Session, cycle: InseminationCycle) -> CycleDetail:
    protocol = db.get(Protocol, cycle.protocol_id) if cycle.protocol_id is not None else None
    return _out(cycle, _names(db, [cycle]), date.today(), CycleDetail,
                protocol_id=cycle.protocol_id, protocol_name=protocol.name if protocol else None,
                schedule=[ScheduleStepOut(**s) for s in protocol_rules.insemination_schedule(
                    cycle, _template(db, cycle), date.today())],
                protocol_start_date=cycle.protocol_start_date,
                follicle_check_date=cycle.follicle_check_date, follicle_side=cycle.follicle_side,
                follicle_size_mm=float(cycle.follicle_size_mm) if cycle.follicle_size_mm is not None else None,
                follicle_finding=cycle.follicle_finding_recorded, notes=cycle.notes,
                source_reference=cycle.source_reference,
                treatments=[TreatmentOut(step=t.step, treatment_date=t.treatment_date, treatment_time=t.treatment_time,
                                         treatment=t.treatment_recorded, protocol_step_id=t.protocol_step_id)
                            for t in cycle.treatments],
                checks=[CheckOut(check_id=c.check_id, check_date=c.check_date, result=c.result, notes=c.notes)
                        for c in _sorted_checks(cycle)],
                calving=_calving_of(db, cycle))


def _calving_of(db: Session, cycle: InseminationCycle) -> Optional[CalvingOut]:
    row = db.query(InseminationCalving).filter(InseminationCalving.cycle_id == cycle.cycle_id,
                                               InseminationCalving.organization_id == cycle.organization_id).first()
    if row is None:
        return None
    return CalvingOut(calving_id=row.calving_id, outcome=row.outcome, calving_date=row.calving_date,
                      date_basis=row.date_basis, recorded_as=row.recorded_as, calf_sex=row.calf_sex,
                      gestation_days=row.gestation_days, notes=row.notes)


@router.get("/", response_model=CycleList)
def list_cycles(view: Optional[Literal["awaiting", "overdue"]] = Query(None),
                search: Optional[str] = Query(None, max_length=100),
                db: Session = Depends(get_db),
                current_user: User = Depends(require_role(*READ_ROLES))) -> CycleList:
    """Every cycle, newest first; `view=awaiting` is the worklist of checks still to do, `overdue` those past due."""
    query = (db.query(InseminationCycle).options(selectinload(InseminationCycle.checks))
             .filter(InseminationCycle.organization_id == current_user.organization_id))
    if search:
        query = query.filter(InseminationCycle.animal_tag.ilike(f"%{search.strip()}%"))
    cycles = query.order_by(InseminationCycle.insemination_date.desc().nullslast(),
                            InseminationCycle.cycle_id.desc()).all()
    today, names = date.today(), _names(db, cycles)
    items = [_out(c, names, today) for c in cycles]
    awaiting = [i for i in items if i.status in ("Awaiting check", "Recheck")]
    overdue = [i for i in awaiting if i.overdue]
    shown = overdue if view == "overdue" else awaiting if view == "awaiting" else items
    return CycleList(items=shown, total=len(shown), awaiting=len(awaiting), overdue=len(overdue))


@router.get("/rate", response_model=RateOut)
def insemination_rate(db: Session = Depends(get_db),
                      current_user: User = Depends(require_role(*READ_ROLES))) -> RateOut:
    """The insemination pregnancy rate, apart from every ET figure (FR7.29)."""
    cycles = (db.query(InseminationCycle).options(selectinload(InseminationCycle.checks))
              .filter(InseminationCycle.organization_id == current_user.organization_id,
                      InseminationCycle.decision == "Inseminated").all())
    results = [_first_result(c) for c in cycles]
    with_result = sum(1 for r in results if r)
    pregnant = sum(1 for r in results if r == "Pregnant")
    awaiting = len(cycles) - with_result
    if with_result < FEWEST_RESULTS:
        return RateOut(inseminations=len(cycles), with_result=with_result, pregnant=pregnant, awaiting=awaiting,
                       statement=f"{with_result} inseminations have a result: too few to state a rate (fewer than "
                                 f"{FEWEST_RESULTS}). {pregnant} pregnant; {awaiting} still without a result.")
    rate = round(pregnant / with_result * 100, 1)
    return RateOut(inseminations=len(cycles), with_result=with_result, pregnant=pregnant, awaiting=awaiting,
                   rate_pct=rate, statement=f"{rate}% pregnant: {pregnant} of {with_result} inseminations with a "
                                            f"result; {awaiting} still without one.")


@router.get("/{cycle_id}", response_model=CycleDetail)
def get_cycle(cycle_id: int, db: Session = Depends(get_db),
              current_user: User = Depends(require_role(*READ_ROLES))) -> CycleDetail:
    return _detail(db, _owned(db, current_user, cycle_id))


@router.post("/", response_model=CycleDetail, status_code=status.HTTP_201_CREATED)
def create_cycle(payload: CycleCreate, db: Session = Depends(get_db),
                 current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> CycleDetail:
    """Record a cycle: treatment steps, follicle check and decision; an insemination's own details when inseminated."""
    recipient = db.query(Recipient).filter(Recipient.recipient_id == payload.recipient_id,
                                           Recipient.organization_id == current_user.organization_id).first()
    if recipient is None:
        raise HTTPException(422, "recipient_id does not identify a cow in your organization")
    if payload.decision == "Inseminated":
        refusal, _ = recipient_availability(db, recipient.recipient_id, current_user.organization_id,
                                            payload.insemination_date)
        if refusal:
            raise HTTPException(409, refusal)
    from app.services import order_spine

    client_id = order_spine.check_insemination_line(db, current_user.organization_id, payload.order_line_id,
                                                    payload.client_id)
    cycle = InseminationCycle(
        organization_id=current_user.organization_id, animal_tag=recipient.tag_id, recipient_id=recipient.recipient_id,
        client_id=client_id, order_line_id=payload.order_line_id, farm_id=payload.farm_id, protocol_id=payload.protocol_id,
        protocol_start_date=payload.protocol_start_date,
        follicle_check_date=payload.follicle_check_date, follicle_side=payload.follicle_side,
        follicle_size_mm=payload.follicle_size_mm, follicle_finding_recorded=payload.follicle_finding,
        decision=payload.decision, decision_reason=(payload.decision_reason or "").strip() or None,
        insemination_date=payload.insemination_date, insemination_time=payload.insemination_time,
        sire_id=payload.sire_id if payload.decision == "Inseminated" else None,
        semen_type=payload.semen_type if payload.decision == "Inseminated" else None,
        sorted_sex=payload.sorted_sex if payload.decision == "Inseminated" else None,
        straw_batch=payload.straw_batch if payload.decision == "Inseminated" else None,
        technician_id=payload.technician_id, notes=payload.notes,
        source_reference=f"entered by {current_user.username}")
    for step, t in enumerate(sorted(payload.treatments, key=lambda t: (t.treatment_date, t.treatment_time or "")), 1):
        cycle.treatments.append(InseminationTreatment(organization_id=current_user.organization_id, step=step,
                                                      treatment_date=t.treatment_date, treatment_time=t.treatment_time,
                                                      treatment_recorded=t.treatment))
    db.add(cycle)
    db.commit()
    return _detail(db, _owned(db, current_user, cycle.cycle_id))


class CycleChange(BaseModel):
    """What is linked to a cycle once known (SRS FR2.52, FR4.30): its client, its farm and its notes."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    client_id: Optional[int] = None
    farm_id: Optional[int] = None
    notes: Optional[str] = Field(None, max_length=5000)


@router.patch("/{cycle_id}", response_model=CycleDetail)
def change_cycle(cycle_id: int, payload: CycleChange, db: Session = Depends(get_db),
                 current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> CycleDetail:
    """Link a cycle to its client or farm when they become known (Phase 4c); None unlinks it. The farm must be one
    of the register's and the client one of the organization's (checked at the flush)."""
    cycle = _owned(db, current_user, cycle_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(cycle, field, value)
    db.commit()
    return _detail(db, _owned(db, current_user, cycle_id))


@router.post("/{cycle_id}/calving", response_model=CycleDetail, status_code=status.HTTP_201_CREATED)
def record_calving(cycle_id: int, payload: CalvingIn, db: Session = Depends(get_db),
                   current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> CycleDetail:
    """SRS FR4.32 (Phase 4d): the calving or loss of an insemination, once, not before it, with its gestation from
    the insemination date when both are dated; an undated outcome is kept as written, never estimated."""
    cycle = _owned(db, current_user, cycle_id)
    if cycle.decision != "Inseminated":
        raise HTTPException(409, f"This cycle's decision is {cycle.decision}: only an insemination calves.")
    if db.query(InseminationCalving).filter(InseminationCalving.cycle_id == cycle.cycle_id).first() is not None:
        raise HTTPException(409, "This insemination already has its calving or loss recorded.")
    when = payload.calving_date
    if when is not None and cycle.insemination_date is not None and when < cycle.insemination_date:
        raise HTTPException(422, f"The calving date {when} is before the insemination on {cycle.insemination_date}.")
    db.add(InseminationCalving(
        organization_id=current_user.organization_id, cycle_id=cycle.cycle_id, calving_date=when,
        date_basis="recorded" if when is not None else "not_recorded",
        recorded_as=(payload.recorded_as or "").strip() or None, outcome=payload.outcome, calf_sex=payload.calf_sex,
        gestation_days=(when - cycle.insemination_date).days if when and cycle.insemination_date else None,
        notes=payload.notes, recorded_by_user_id=current_user.user_id))
    db.commit()
    return _detail(db, _owned(db, current_user, cycle_id))


@router.post("/{cycle_id}/checks", response_model=CycleDetail, status_code=status.HTTP_201_CREATED)
def record_check(cycle_id: int, payload: CheckCreate, db: Session = Depends(get_db),
                 current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> CycleDetail:
    """A pregnancy check for an insemination, by the same rules as a transfer's (FR4.32)."""
    cycle = _owned(db, current_user, cycle_id)
    if cycle.decision != "Inseminated":
        raise HTTPException(409, f"This cycle's decision is {cycle.decision}: only an insemination is checked.")
    if payload.check_date < cycle.insemination_date:
        raise HTTPException(422, f"A check ({payload.check_date.isoformat()}) cannot be dated before the insemination ({cycle.insemination_date.isoformat()}).")
    checks = _sorted_checks(cycle)
    if any(c.check_date == payload.check_date for c in checks):
        raise HTTPException(409, "A check already exists for this insemination on that date.")
    if payload.result == "Lost" and not any(c.result == "Pregnant" for c in checks):
        raise HTTPException(422, "\"Lost\" records a pregnancy confirmed earlier; no check recorded her pregnant.")
    db.add(InseminationCheck(organization_id=current_user.organization_id, cycle_id=cycle.cycle_id,
                             check_date=payload.check_date, result=payload.result, notes=payload.notes))
    db.commit()
    db.expire_all()
    return _detail(db, _owned(db, current_user, cycle_id))


# ── A cycle that runs its protocol (SRS FR4.33, Phase 1 step 22) ─────────────────────────────────────────────────

@router.post("/{cycle_id}/treatments", response_model=CycleDetail, status_code=status.HTTP_201_CREATED)
def record_treatment(cycle_id: int, payload: StepRecord, db: Session = Depends(get_db),
                     current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> CycleDetail:
    """A treatment given during the cycle: a step of its protocol (it then leaves the worklist), or one it does not
    name, said in words."""
    cycle = _owned(db, current_user, cycle_id)
    text = (payload.treatment or "").strip()
    if payload.protocol_step_id is not None:
        step = next((s for s in _template(db, cycle) if s.step_id == payload.protocol_step_id), None)
        if step is None:
            raise HTTPException(422, "That step is not part of this cycle's protocol (SRS FR4.33).")
        if any(t.protocol_step_id == step.step_id for t in cycle.treatments):
            raise HTTPException(409, f"{step.step_name} is already recorded for this cycle.")
        text = text or " · ".join(p for p in (step.step_name, step.drug_name, step.dosage, step.route) if p)
    elif not text:
        raise HTTPException(422, "Say which treatment was given, or choose the protocol's step.")
    if cycle.protocol_start_date and payload.treatment_date < cycle.protocol_start_date:
        raise HTTPException(422, "A treatment cannot come before the protocol's start date.")
    db.add(InseminationTreatment(organization_id=current_user.organization_id, cycle_id=cycle.cycle_id,
                                 step=max((t.step for t in cycle.treatments), default=0) + 1,
                                 treatment_date=payload.treatment_date, treatment_time=payload.treatment_time,
                                 treatment_recorded=text[:100], protocol_step_id=payload.protocol_step_id))
    db.commit()
    db.expire_all()
    return _detail(db, _owned(db, current_user, cycle_id))


@router.post("/{cycle_id}/decision", response_model=CycleDetail)
def record_decision(cycle_id: int, payload: DecisionIn, db: Session = Depends(get_db),
                    current_user: User = Depends(require_role(*ET_WRITE_ROLES))) -> CycleDetail:
    """The decision that ends a cycle still running its protocol: its remaining steps leave the worklist."""
    cycle = _owned(db, current_user, cycle_id)
    if cycle.decision != protocol_rules.OPEN_DECISION:
        raise HTTPException(409, f"This cycle's decision is already recorded: {cycle.decision}.")
    if payload.decision == "Inseminated":
        if cycle.protocol_start_date and payload.insemination_date < cycle.protocol_start_date:
            raise HTTPException(422, "The insemination cannot come before the protocol's start date.")
        refusal, _ = recipient_availability(db, cycle.recipient_id, current_user.organization_id,
                                            payload.insemination_date)
        if refusal:
            raise HTTPException(409, refusal)
    inseminated = payload.decision == "Inseminated"
    cycle.decision = payload.decision
    cycle.decision_reason = (payload.decision_reason or "").strip() or None
    cycle.insemination_date = payload.insemination_date
    cycle.insemination_time = payload.insemination_time if inseminated else None
    cycle.sire_id = payload.sire_id if inseminated else None
    cycle.semen_type = payload.semen_type if inseminated else None
    cycle.sorted_sex = payload.sorted_sex if inseminated else None
    cycle.straw_batch = payload.straw_batch if inseminated else None
    if payload.technician_id is not None:
        cycle.technician_id = payload.technician_id
    db.commit()
    db.expire_all()
    return _detail(db, _owned(db, current_user, cycle_id))
