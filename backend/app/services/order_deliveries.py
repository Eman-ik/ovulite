"""An order's handovers to its client, and its history (owner, 10 December 2026; DEC-175, phase 4 part 1).

The programme commits to a pregnancy confirmed at the order's check (``delivered_basis``; the second check, PC2, for a
new order): a calving is welcome, not the promise, and a loss after the confirmation is "confirmed, then lost", not
replaced. The records decide which pregnancies are confirmed (``order_progress.classify``); an administrator records
handing them over:

* ``hand_over()``: only the order's confirmed pregnancies, each once, on a day not before its record. Partial
  handovers are allowed. When the pregnancies handed over reach the number ordered the order is Completed.
* ``void_handover()``: with a reason, never deleted. A Completed order whose handovers fall below the number ordered
  returns to In progress, as a correction with that reason (FR2.46).
* ``history()``: what happened to the order, from its records, with who recorded each from the audit trail.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, LAB_READ_ROLES
from app.models.audit_event import AuditEvent
from app.models.calving_record import CalvingRecord
from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.embryo_bank import EmbryoThaw
from app.models.et_transfer import ETTransfer
from app.models.insemination import InseminationCheck, InseminationCycle
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.order_delivery import OrderDelivery
from app.models.pregnancy_check import PregnancyCheck
from app.models.user import User
from app.services import embryo_codes, opu_lines, order_ending, order_progress
from app.services.audit import RECORD_CREATED, RECORD_UPDATED
from app.services.corrections import note_corrections
from app.services.pregnancy_results import normalize_pregnancy_result
from app.services.voiding import void

HANDED_OVER_FROM = ("In progress", "Completed", "Closed")  # Closed: DEC-182, its confirmed ones still handed over


def day(d: Optional[date]) -> str:
    return f"{d.day} {d:%b %Y}" if d else "an unrecorded day"


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _key(delivery: OrderDelivery) -> tuple[str, int]:
    return ("transfer", delivery.transfer_id) if delivery.transfer_id is not None else ("insemination", delivery.cycle_id)


def live(db: Session, order_id: int, org_id: int) -> list[OrderDelivery]:
    return (db.query(OrderDelivery).filter(OrderDelivery.order_id == order_id, OrderDelivery.organization_id == org_id)
            .order_by(OrderDelivery.delivered_on, OrderDelivery.delivery_id).all())


def hand_over(db: Session, order: ClientOrder, transfer_ids: list[int], cycle_ids: list[int], delivered_on: date,
              note: Optional[str], user: User) -> list[OrderDelivery]:
    """Record the confirmed pregnancies handed to the client on one day; refuse the whole handover on any one."""
    if order.status not in HANDED_OVER_FROM:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"This order is {order.status}: pregnancies are handed over on an order In progress")
    if not order.delivered_basis:
        raise HTTPException(status.HTTP_409_CONFLICT, "What counts as a confirmed pregnancy is not recorded for this "
                                                      "order: set it first (first check, second check, or days after)")
    p = order_progress.progress(db, order, user.organization_id)
    records = {(r["kind"], r["record_id"]): r for line in p["lines"] for r in line["records"]}
    wanted = [("transfer", i) for i in transfer_ids] + [("insemination", i) for i in cycle_ids]
    for kind, record_id in wanted:
        r = records.get((kind, record_id))
        if r is None:
            what = "Transfer" if kind == "transfer" else "Insemination"
            raise HTTPException(422, f"{what} record {record_id} does not serve this order")
        if r["delivery_id"] is not None:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"{r['label']} was handed over on {day(date.fromisoformat(r['handed_over_on']))}")
        if r["state"] != "delivered":
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"{r['label']} is not a confirmed pregnancy under this order's definition: {r['detail']}")
        if r["date"] and delivered_on < date.fromisoformat(r["date"]):
            raise HTTPException(422, f"The handover day ({day(delivered_on)}) is before {r['label']} "
                                f"({day(date.fromisoformat(r['date']))})")
    made = [OrderDelivery(organization_id=user.organization_id, order_id=order.order_id, delivered_on=delivered_on,
                          note=note, recorded_by_id=user.user_id,
                          transfer_id=record_id if kind == "transfer" else None,
                          cycle_id=record_id if kind == "insemination" else None)
            for kind, record_id in wanted]
    db.add_all(made)
    handed = p["handed_over"] + len(made)
    if order.status == "In progress" and order.pregnancies_ordered is not None and handed >= order.pregnancies_ordered \
            and not order_ending.in_laboratory(db, order, user.organization_id):
        # What was ordered is handed over. With embryos still in the laboratory it stays In progress until each is
        # transferred, frozen or discarded, then an administrator completes it (DEC-192, order_handoffs).
        order.status = "Completed"
    db.flush()
    return made


def void_handover(db: Session, order: ClientOrder, delivery_id: int, reason: str, user: User) -> None:
    delivery = db.query(OrderDelivery).filter(OrderDelivery.delivery_id == delivery_id,
                                              OrderDelivery.order_id == order.order_id,
                                              OrderDelivery.organization_id == user.organization_id).first()
    if delivery is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That handover is not recorded on this order")
    void(delivery, user, reason)
    db.flush()
    handed = len(live(db, order.order_id, user.organization_id))
    if order.status == "Completed" and order.pregnancies_ordered is not None and handed < order.pregnancies_ordered:
        # Fewer handed over than ordered: the order is open again, as a correction with the void's reason (FR2.46).
        note_corrections(db, order, {}, delivery.void_reason, user, also={"status": ("Completed", "In progress")})
        order.status = "In progress"


def refuse_unlinking(db: Session, org_id: int, *, transfer_id: Optional[int] = None,
                     cycle_id: Optional[int] = None, what: str) -> None:
    """A pregnancy handed over stays with its order: void the handover first."""
    q = db.query(OrderDelivery).filter(OrderDelivery.organization_id == org_id)
    q = q.filter(OrderDelivery.transfer_id == transfer_id) if transfer_id is not None \
        else q.filter(OrderDelivery.cycle_id == cycle_id)
    handed = q.first()
    if handed is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{what} was handed over to the client on "
                            f"{day(handed.delivered_on)}: void the handover first")


# ── History ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def _creators(db: Session, org_id: int, target_type: str, ids: list[int]) -> dict[int, str]:
    """Who recorded each record, from the audit trail (none for imported records written without an actor)."""
    if not ids:
        return {}
    rows = (db.query(AuditEvent.target_id, AuditEvent.actor_label)
            .filter(AuditEvent.event_type == RECORD_CREATED, AuditEvent.target_type == target_type,
                    AuditEvent.organization_id == org_id, AuditEvent.target_id.in_([str(i) for i in ids]))
            .order_by(AuditEvent.audit_id))
    out: dict[int, str] = {}
    for target_id, label in rows:
        if label and target_id and target_id.isdigit():
            out.setdefault(int(target_id), label)
    return out


def _name(user: Optional[User]) -> Optional[str]:
    return (user.full_name or user.username) if user else None


def _event(on, kind: str, what: str, detail: Optional[str] = None, who: Optional[str] = None,
           link: Optional[str] = None, at: Optional[datetime] = None) -> dict:
    when = on.date() if isinstance(on, datetime) else on
    return {"on": when, "kind": kind, "what": what, "detail": detail, "who": who, "link": link,
            "_at": at or (on if isinstance(on, datetime) else None)}


def history(db: Session, order: ClientOrder, user: User) -> list[dict]:
    """The order's events, oldest first; an undated one comes last, never estimated (as the case history does)."""
    org = user.organization_id
    admin = user.role in ADMIN_ROLES  # the words sent to a client are the administrators' (DEC-187)
    lab = user.role in LAB_READ_ROLES  # laboratory steps link to their records only for those who read them
    events: list[dict] = []

    created_by = _creators(db, org, "client_order", [order.order_id]).get(order.order_id)
    events.append(_event(order.created_at, "order", "Order recorded",
                         f"{order.pregnancies_ordered} pregnancies ordered" if order.pregnancies_ordered is not None
                         else None, created_by))
    if order.started_at and order.started_by_id:  # Start order; begun by a record, the status change says who (DEC-181)
        starter = db.get(User, order.started_by_id) if order.started_by_id else None
        events.append(_event(order.started_at, "order", "Order started",
                             f"First work planned for {day(order.planned_start_on)}"
                             + (f", for {_name(order.assigned_to)}" if order.assigned_to else ""), _name(starter)))
    for when, label, after in (db.query(AuditEvent.occurred_at, AuditEvent.actor_label, AuditEvent.detail)
                               .filter(AuditEvent.event_type == RECORD_UPDATED, AuditEvent.target_type == "client_order",
                                       AuditEvent.organization_id == org,
                                       AuditEvent.target_id == str(order.order_id))
                               .order_by(AuditEvent.audit_id)):
        now = (after or {}).get("after") or {}
        new = now.get("status")
        old = ((after or {}).get("before") or {}).get("status")
        if new and new != old and not (old == "New" and new == "In progress" and order.started_by_id):
            events.append(_event(when, "status", f"Order {new}", f"From {old}" if old else None, label))
        # DEC-176: a shortfall's remedy chosen, and the client told of left-over embryos.
        if now.get("shortfall_plan") == "Frozen embryos":
            events.append(_event(when, "follow-up", "Shortfall: the order's frozen embryos chosen", None, label))
        elif now.get("shortfall_plan") == "Another OPU" or (now.get("another_opu_on") and order.shortfall_plan == "Another OPU"):
            planned = now.get("another_opu_on") or (order.another_opu_on.isoformat() if order.another_opu_on else None)
            events.append(_event(when, "follow-up", "Shortfall: another OPU planned",
                                 f"OPU on {day(date.fromisoformat(planned))}" if planned else None, label))
        if now.get("leftover_told_on"):
            way, words = now.get("leftover_told_way"), now.get("leftover_told_text")
            quoted = f"\u201c{words}\u201d" if words and admin else None
            said = ": ".join(x for x in (way, quoted) if x)
            events.append(_event(when, "follow-up", "Client told: left-over embryos discarded", said or None, label))

    lines = db.query(ClientOrderLine).filter(ClientOrderLine.order_id == order.order_id,
                                             ClientOrderLine.organization_id == org).all()
    line_ids = [line.line_id for line in lines]
    if line_ids:
        sessions = db.query(OPUSession).filter(opu_lines.serving(line_ids),  # DEC-206: pooled with another order too
                                               OPUSession.organization_id == org).all()
        made = _creators(db, org, "opu_session", [s.opu_id for s in sessions])
        for s in sessions:
            events.append(_event(s.opu_date, "laboratory", "OPU session",
                                 f"Donor {s.donor_label}" + (f", {s.oocytes_recovered} oocytes recovered"
                                                             if s.oocytes_recovered is not None else ""),
                                 made.get(s.opu_id), f"/opu/{s.opu_id}" if lab else None))
        batches = db.query(IVFBatch).filter(IVFBatch.order_line_id.in_(line_ids), IVFBatch.organization_id == org).all()
        made = _creators(db, org, "ivf_batch", [b.ivf_batch_id for b in batches])
        embryos: dict[int, int] = {}
        for (batch_id,) in db.query(Embryo.ivf_batch_id).filter(Embryo.organization_id == org,
                                                                Embryo.ivf_batch_id.in_([b.ivf_batch_id for b in batches])):
            embryos[batch_id] = embryos.get(batch_id, 0) + 1
        for b in batches:
            n = embryos.get(b.ivf_batch_id, 0)
            events.append(_event(b.ivf_date, "laboratory", "IVF batch",
                                 f"{n} embryo{'s' if n != 1 else ''} recorded from it" if n else "No embryos recorded yet",
                                 made.get(b.ivf_batch_id), f"/lab/batches/{b.ivf_batch_id}" if lab else None))

        transfers = db.query(ETTransfer).filter(ETTransfer.order_line_id.in_(line_ids),
                                                ETTransfer.organization_id == org).all()
        made = _creators(db, org, "et_transfer", [t.transfer_id for t in transfers])
        ids = [t.transfer_id for t in transfers]
        checks: dict[int, list[PregnancyCheck]] = {}
        if ids:
            for c in (db.query(PregnancyCheck).filter(PregnancyCheck.transfer_id.in_(ids),
                                                      PregnancyCheck.organization_id == org)
                      .order_by(PregnancyCheck.check_date, PregnancyCheck.check_id)):
                checks.setdefault(c.transfer_id, []).append(c)
        checked_by = _creators(db, org, "pregnancy_check", [c.check_id for rows in checks.values() for c in rows])
        for t in transfers:
            label = f"ET {t.et_number}" if t.et_number is not None else f"Transfer record {t.transfer_id}"
            link = f"/transfers/{t.transfer_id}"
            events.append(_event(t.et_date, "transfer", f"{label}: embryo transferred",
                                 f"Recipient {t.recipient.tag_id}" if t.recipient else None, made.get(t.transfer_id), link))
            rows = checks.get(t.transfer_id)
            if rows:
                for n, c in enumerate(rows):
                    events.append(_event(c.check_date, "check", f"{label}: {c.result}",
                                         "First check" if n == 0 else ("Second check" if n == 1 else "A later check"),
                                         checked_by.get(c.check_id), link))
            else:
                for n, (when, result) in enumerate(((t.pc1_date, t.pc1_result), (t.pc2_date, t.pc2_result))):
                    result = normalize_pregnancy_result(result)
                    if result:
                        events.append(_event(when, "check", f"{label}: {result}",
                                             "First check" if n == 0 else "Second check", None, link))
        if ids:
            for c in db.query(CalvingRecord).filter(CalvingRecord.transfer_id.in_(ids),
                                                    CalvingRecord.organization_id == org):
                t = next(t for t in transfers if t.transfer_id == c.transfer_id)
                label = f"ET {t.et_number}" if t.et_number is not None else f"Transfer record {t.transfer_id}"
                events.append(_event(c.calving_date, "calving", f"{label}: {c.outcome}", None, None,
                                     f"/transfers/{t.transfer_id}"))

        cycles = db.query(InseminationCycle).filter(InseminationCycle.order_line_id.in_(line_ids),
                                                    InseminationCycle.organization_id == org).all()
        made = _creators(db, org, "insemination_cycle", [c.cycle_id for c in cycles])
        for c in cycles:
            label = f"Cow {c.animal_tag or 'not recorded'} inseminated" + (f" ({c.code})" if c.code else "")
            events.append(_event(c.insemination_date, "insemination", label, None,
                                 made.get(c.cycle_id), f"/insemination/{c.cycle_id}"))
            for k in (db.query(InseminationCheck).filter(InseminationCheck.cycle_id == c.cycle_id,
                                                         InseminationCheck.organization_id == org)
                      .order_by(InseminationCheck.check_date, InseminationCheck.check_id)):
                events.append(_event(k.check_date, "check", f"{label}: {k.result}", None, None,
                                     f"/insemination/{c.cycle_id}"))

    # Embryos discarded (DEC-176: left over without storage, or any other reason), from the audit trail, by day and person;
    # embryos frozen, by their freezing day (who froze them from the audit trail); each thaw (DEC-204).
    if line_ids:
        order_embryos = db.query(Embryo).filter(Embryo.organization_id == org, Embryo.order_line_id.in_(line_ids)).all()
        watched = [e.embryo_id for e in order_embryos if e.status == "Discarded" or e.freezing_date]
        discards: dict[tuple, list] = {}
        froze_by: dict[int, Optional[str]] = {}
        if watched:
            for when, label, target, detail in (
                    db.query(AuditEvent.occurred_at, AuditEvent.actor_label, AuditEvent.target_id, AuditEvent.detail)
                    .filter(AuditEvent.event_type == RECORD_UPDATED, AuditEvent.target_type == "embryo",
                            AuditEvent.organization_id == org, AuditEvent.target_id.in_([str(i) for i in watched]))
                    .order_by(AuditEvent.audit_id)):
                now = (detail or {}).get("after") or {}
                if now.get("status") == "Discarded":
                    discards.setdefault((when.date(), label, now.get("discarded_reason")), []).append(when)
                elif now.get("status") == "Frozen":
                    froze_by[int(target)] = label
        for (on, label, reason), times in discards.items():
            events.append(_event(on, "discard", f"{plural(len(times), 'embryo')} discarded", reason, label,
                                 at=min(times)))
        frozen: dict[tuple, list[Embryo]] = {}
        for e in order_embryos:
            if e.freezing_date:
                frozen.setdefault((e.freezing_date, froze_by.get(e.embryo_id)), []).append(e)
        for (on, label), group in frozen.items():
            events.append(_event(on, "embryo", f"{plural(len(group), 'embryo')} frozen",
                                 ", ".join(embryo_codes.label(e) for e in group), label))
        if order_embryos:
            by_id = {e.embryo_id: e for e in order_embryos}
            for thaw in db.query(EmbryoThaw).filter(EmbryoThaw.organization_id == org,
                                                    EmbryoThaw.embryo_id.in_(list(by_id))):
                who = db.get(User, thaw.recorded_by_user_id) if thaw.recorded_by_user_id else None
                events.append(_event(thaw.thawed_at.astimezone(), "embryo",
                                     f"{embryo_codes.label(by_id[thaw.embryo_id])} "
                                     + ("thawed" if thaw.survived else "did not survive thawing"),
                                     None, _name(who), f"/embryos/{thaw.embryo_id}" if lab else None))

    handovers = (db.query(OrderDelivery).filter(OrderDelivery.order_id == order.order_id,
                                                OrderDelivery.organization_id == org)
                 .execution_options(include_voided=True).order_by(OrderDelivery.delivery_id).all())
    labels = _record_labels(db, org, handovers)
    for d in handovers:
        events.append(_event(d.delivered_on, "handover", f"Handed over: {labels[_key(d)]}", d.note,
                             _name(d.recorded_by), None, d.created_at))
        if d.voided_at:
            voider = db.get(User, d.voided_by_user_id) if d.voided_by_user_id else None
            events.append(_event(d.voided_at, "handover", f"Handover of {labels[_key(d)]} voided", d.void_reason,
                                 _name(voider)))

    dated = sorted((e for e in events if e["on"] is not None),
                   key=lambda e: (e["on"], _naive(e["_at"]) or datetime.min))
    return [{k: v for k, v in e.items() if k != "_at"} for e in dated + [e for e in events if e["on"] is None]]


def _naive(at: Optional[datetime]) -> Optional[datetime]:
    return at.replace(tzinfo=None) if at is not None and at.tzinfo else at


def _record_labels(db: Session, org: int, handovers: list[OrderDelivery]) -> dict[tuple[str, int], str]:
    """What each handover handed over, also when its record was voided since."""
    labels: dict[tuple[str, int], str] = {}
    t_ids = [d.transfer_id for d in handovers if d.transfer_id is not None]
    c_ids = [d.cycle_id for d in handovers if d.cycle_id is not None]
    if t_ids:
        for transfer_id, et in (db.query(ETTransfer.transfer_id, ETTransfer.et_number)
                                .filter(ETTransfer.transfer_id.in_(t_ids), ETTransfer.organization_id == org)
                                .execution_options(include_voided=True)):
            labels[("transfer", transfer_id)] = f"ET {et}" if et is not None else f"Transfer record {transfer_id}"
    if c_ids:
        for cycle_id, code, tag, day in (db.query(InseminationCycle.cycle_id, InseminationCycle.code,
                                                  InseminationCycle.animal_tag, InseminationCycle.insemination_date)
                                         .filter(InseminationCycle.cycle_id.in_(c_ids),
                                                 InseminationCycle.organization_id == org)):
            labels[("insemination", cycle_id)] = order_progress.insemination_label(code, tag, day)
    for d in handovers:
        labels.setdefault(_key(d), f"{_key(d)[0].capitalize()} record {_key(d)[1]}")
    return labels
