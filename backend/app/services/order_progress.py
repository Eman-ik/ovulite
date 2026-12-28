"""An order's progress, computed from the records linked to it (SRS FR2.56, FR2.57; migration 034, DEC-108).

Every transfer and insemination linked to one of the order's lines is put in exactly one state:

* **delivered**: it meets the order's definition (``delivered_basis``): pregnant at the first check, at the second
  check, or at a check at least ``delivered_min_days`` days after the transfer or insemination, with no result
  before it saying otherwise. A recorded live birth meets any definition. A loss recorded after delivery leaves it
  delivered and is counted apart (``delivered_then_lost``): whether it is replaced is for the order's terms;
* **pregnant**: only when the order records no definition: pregnant at the last check (or a live birth recorded),
  neither delivered nor awaiting a check, since what would deliver it is not known;
* **awaiting**: no result yet, or pregnant with the check that would deliver it still to come;
* **failed**: not pregnant at the first check;
* **lost**: pregnant, then a later check found her not pregnant or a loss was recorded, before delivery;
* **lost_to_follow_up**: never checked as far as the definition needs (migration 033); not a result.

An order with no definition recorded (all 20 imported orders) has ``delivered`` null and says why: "pregnancies of
3 months" in the terms is text, and a guessed translation would be a figure nobody decided. Its other states are
still computed. Nothing typed in counts toward progress: the figures the order sheets wrote (``reported_*``) are
returned beside the computed ones, and each one that differs is listed (FR2.57).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

from sqlalchemy.orm import Session, joinedload

from app.models.calving_record import CalvingRecord
from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.insemination import InseminationCheck, InseminationCycle
from app.models.order_delivery import OrderDelivery
from app.models.pregnancy_check import PregnancyCheck
from app.services.pregnancy_results import normalize_pregnancy_result
from app.services.transfer_labels import FAILED_TEXT, failed

STATES = ("delivered", "pregnant", "awaiting", "failed", "lost", "lost_to_follow_up")
RESULTS = ("Pregnant", "Open", "Lost")  # Recheck is not a result
NO_DEFINITION = ("What counts as a delivered pregnancy is not recorded for this order, so delivered pregnancies are "
                 "not counted. An administrator sets it on the order (first check, second check, or days after).")


def definition_text(order: ClientOrder) -> Optional[str]:
    if order.delivered_basis == "First check":
        return "Pregnant at the first check"
    if order.delivered_basis == "Second check":
        return "Pregnant at the second check"
    if order.delivered_basis == "Days after":
        return f"Pregnant at a check at least {order.delivered_min_days} days after the transfer or insemination"
    return None


@dataclass
class Course:
    """What the records say happened to one transfer or insemination, in order."""
    kind: str  # "transfer" or "insemination"
    record_id: int
    label: str
    on: Optional[date]
    results: list[tuple[Optional[int], str]] = field(default_factory=list)  # (days after, Pregnant/Open/Lost)
    live_birth: bool = False
    loss_recorded: bool = False  # an abortion or stillbirth
    lost_to_follow_up: bool = False
    failed_transfer: bool = False  # the embryo was not deposited (DEC-186): a failed record, never awaiting


def _days(start: Optional[date], end: Optional[date]) -> Optional[int]:
    return (end - start).days if start and end else None


def _on(course: Course, i: int) -> Optional[str]:
    """The day of the course's i-th result (its record's day plus the days after), or None."""
    if len(course.results) <= i or course.on is None or course.results[i][0] is None:
        return None
    return (course.on + timedelta(days=course.results[i][0])).isoformat()


def transfer_courses(db: Session, transfers: list[ETTransfer], org_id: int) -> list[Course]:
    ids = [t.transfer_id for t in transfers]
    checks: dict[int, list[PregnancyCheck]] = {i: [] for i in ids}
    calvings: dict[int, list[str]] = {i: [] for i in ids}
    if ids:
        for c in (db.query(PregnancyCheck).filter(PregnancyCheck.transfer_id.in_(ids),
                                                  PregnancyCheck.organization_id == org_id)
                  .order_by(PregnancyCheck.check_date, PregnancyCheck.check_id)):
            checks[c.transfer_id].append(c)
        for transfer_id, outcome in (db.query(CalvingRecord.transfer_id, CalvingRecord.outcome)
                                     .filter(CalvingRecord.transfer_id.in_(ids),
                                             CalvingRecord.organization_id == org_id)):
            calvings[transfer_id].append(outcome)
    courses = []
    for t in transfers:
        label = f"ET {t.et_number}" if t.et_number is not None else f"Transfer record {t.transfer_id}"
        course = Course("transfer", t.transfer_id, label, t.et_date, lost_to_follow_up=t.follow_up_lost_on is not None,
                        failed_transfer=failed(t))
        if checks[t.transfer_id]:  # the checks as recorded; older records carry theirs on the transfer
            course.results = [(c.days_post_transfer if c.days_post_transfer is not None else _days(t.et_date, c.check_date),
                               c.result) for c in checks[t.transfer_id] if c.result in RESULTS]
        else:
            for when, result in ((t.pc1_date, t.pc1_result), (t.pc2_date, t.pc2_result)):
                result = normalize_pregnancy_result(result)
                if result in RESULTS:
                    course.results.append((_days(t.et_date, when), result))
        course.live_birth = "Live Birth" in calvings[t.transfer_id]
        course.loss_recorded = any(o in ("Abortion", "Stillbirth") for o in calvings[t.transfer_id])
        courses.append(course)
    return courses


def insemination_label(code: str | None, tag: str | None, day) -> str:
    """An insemination as people know it: the sheet's code where it has one, else the cow and the day (never the row's id)."""
    cow = f"cow {tag}" if tag else "cow not recorded"
    if code:
        return f"Insemination {code} ({cow})"
    return f"Insemination of {cow}" + (f", {day.day} {day:%b %Y}" if day else "")


def insemination_courses(db: Session, cycles: list[InseminationCycle], org_id: int) -> list[Course]:
    ids = [c.cycle_id for c in cycles]
    checks: dict[int, list[InseminationCheck]] = {i: [] for i in ids}
    if ids:
        for c in (db.query(InseminationCheck).filter(InseminationCheck.cycle_id.in_(ids),
                                                     InseminationCheck.organization_id == org_id)
                  .order_by(InseminationCheck.check_date, InseminationCheck.check_id)):
            checks[c.cycle_id].append(c)
    return [Course("insemination", c.cycle_id, insemination_label(c.code, c.animal_tag, c.insemination_date),
                   c.insemination_date,
                   results=[(_days(c.insemination_date, k.check_date), k.result) for k in checks[c.cycle_id]
                            if k.result in RESULTS])
            for c in cycles]


def classify(course: Course, basis: Optional[str], min_days: Optional[int]) -> dict:
    """The record's state under the definition, with a sentence saying why (``delivered`` None without one)."""
    results = course.results
    if course.failed_transfer:
        return {"state": "failed", "pregnant_at_first": False, "pregnant_at_second": False, "ever_pregnant": False,
                "delivered_then_lost": False, "detail": FAILED_TEXT}
    facts = {
        "pregnant_at_first": bool(results) and results[0][1] == "Pregnant",
        "pregnant_at_second": len(results) > 1 and results[0][1] == results[1][1] == "Pregnant",
        "ever_pregnant": course.live_birth or any(r == "Pregnant" for _, r in results),
        "delivered_then_lost": False,
    }
    at = lambda result, word: _at(result, word, course.kind)  # noqa: E731

    # The first result that meets the definition, with nothing before it saying she was not pregnant.
    delivered_at: Optional[int] = None  # index into results
    if basis:
        for i, (days, result) in enumerate(results):
            if result != "Pregnant":
                break
            if (basis == "First check" and i == 0) or (basis == "Second check" and i == 1) or \
                    (basis == "Days after" and days is not None and days >= min_days):
                delivered_at = i
                break
    if basis and (delivered_at is not None or course.live_birth):
        after = results[delivered_at + 1:] if delivered_at is not None else []
        facts["delivered_then_lost"] = course.loss_recorded or any(r in ("Open", "Lost") for _, r in after)
        why = "Live birth recorded" if delivered_at is None else at(results[delivered_at], "pregnant")
        return {"state": "delivered", **facts,
                "detail": why + ("; a loss was recorded afterwards" if facts["delivered_then_lost"] else "")}

    if results and results[0][1] != "Pregnant" and not facts["ever_pregnant"]:
        return {"state": "failed", **facts, "detail": at(results[0], "not pregnant")}

    # Pregnant, then a later result saying she is not, or a loss recorded.
    pregnant_from = next((i for i, (_, r) in enumerate(results) if r == "Pregnant"), None)
    ended = next((r for r in results[pregnant_from + 1:] if r[1] != "Pregnant"), None) \
        if pregnant_from is not None else None
    if facts["ever_pregnant"] and (ended or course.loss_recorded):
        how = "a loss was recorded" if course.loss_recorded and not ended else at(ended, "found not pregnant").lower()
        return {"state": "lost", **facts, "detail": f"Pregnant, then {how}"}

    if course.lost_to_follow_up:
        return {"state": "lost_to_follow_up", **facts,
                "detail": "Lost to follow-up " + ("after a pregnant result" if facts["ever_pregnant"] else "before a result")}
    if not basis and (course.live_birth or (results and results[-1][1] == "Pregnant")):
        # Without the order's definition a pregnancy is neither delivered nor awaiting a check: it is recorded as is.
        why = "Live birth recorded" if course.live_birth else at(results[-1], "pregnant")
        return {"state": "pregnant", **facts,
                "detail": why + "; not counted as delivered: the order records no definition"}
    detail = "No result yet" if not results else at(results[-1], "pregnant") + (
        "; the check that would deliver it is still to come" if basis else "")
    return {"state": "awaiting", **facts, "detail": detail}


def _at(result: tuple[Optional[int], str], word: str, kind: str) -> str:
    days, _ = result
    return (f"{word.capitalize()} at a check {days} days after the {kind}" if days is not None
            else f"{word.capitalize()} at a check")


def tally(rows: list[dict], basis: Optional[str]) -> dict:
    counts = {state: sum(1 for r in rows if r["state"] == state) for state in STATES}
    return {
        "linked": len(rows),
        "delivered": counts["delivered"] if basis else None,
        "delivered_then_lost": sum(1 for r in rows if r["delivered_then_lost"]) if basis else None,
        "pregnant": counts["pregnant"],  # only without a definition: recorded pregnant, not counted as delivered
        "awaiting": counts["awaiting"],
        "failed": counts["failed"],
        "lost": counts["lost"],
        "lost_to_follow_up": counts["lost_to_follow_up"],
        "pregnant_at_first_check": sum(1 for r in rows if r["pregnant_at_first"]),
        "pregnant_at_second_check": sum(1 for r in rows if r["pregnant_at_second"]),
        "ever_pregnant": sum(1 for r in rows if r["ever_pregnant"]),
        # DEC-175: still awaited, split: no result yet, or pregnant with the confirming check still to come.
        "awaiting_result": sum(1 for r in rows if r["state"] == "awaiting" and not r["ever_pregnant"]),
        "awaiting_confirmation": sum(1 for r in rows if r["state"] == "awaiting" and r["ever_pregnant"]),
    }


def _difference(where: str, figure: str, reported: Optional[int], computed: Optional[int]) -> Optional[dict]:
    if reported is None or reported == computed:
        return None
    return {"where": where, "figure": figure, "reported": reported, "computed": computed}


def progress(db: Session, order: ClientOrder, org_id: int) -> dict:
    """The order's computed progress, per line and in total, with the sheets' figures beside it."""
    return progress_of(db, [order], org_id)[order.order_id]


def progress_of(db: Session, orders: list[ClientOrder], org_id: int) -> dict[int, dict]:
    """Each order's progress by its id, their records read together: a list of a hundred orders took 700 queries one
    by one (DEC-203)."""
    lines: dict[int, list[ClientOrderLine]] = {o.order_id: [] for o in orders}
    for line in (db.query(ClientOrderLine).filter(ClientOrderLine.order_id.in_(lines), ClientOrderLine.organization_id == org_id)
                 .order_by(ClientOrderLine.line_number, ClientOrderLine.line_id)) if orders else []:
        lines[line.order_id].append(line)
    line_ids = [line.line_id for rows in lines.values() for line in rows]
    transfers = (db.query(ETTransfer).filter(ETTransfer.order_line_id.in_(line_ids),
                                             ETTransfer.organization_id == org_id)
                 .order_by(ETTransfer.et_date, ETTransfer.transfer_id).all()) if line_ids else []
    cycles = (db.query(InseminationCycle).filter(InseminationCycle.order_line_id.in_(line_ids),
                                                 InseminationCycle.organization_id == org_id)
              .order_by(InseminationCycle.insemination_date, InseminationCycle.cycle_id).all()) if line_ids else []
    line_of = {("transfer", t.transfer_id): t.order_line_id for t in transfers}
    line_of.update({("insemination", c.cycle_id): c.order_line_id for c in cycles})
    courses: dict[int, list[Course]] = {line_id: [] for line_id in line_ids}
    for course in transfer_courses(db, transfers, org_id) + insemination_courses(db, cycles, org_id):
        courses[line_of[(course.kind, course.record_id)]].append(course)
    # The handovers to the client (DEC-175).
    handovers: dict[int, list[OrderDelivery]] = {o.order_id: [] for o in orders}
    for d in (db.query(OrderDelivery).options(joinedload(OrderDelivery.recorded_by))
              .filter(OrderDelivery.order_id.in_(handovers), OrderDelivery.organization_id == org_id)
              .order_by(OrderDelivery.delivered_on, OrderDelivery.delivery_id)) if orders else []:
        handovers[d.order_id].append(d)
    stored = _stored(db, orders, lines, org_id)
    return {o.order_id: _progress(o, lines[o.order_id], courses, handovers[o.order_id], stored[o.order_id]) for o in orders}


def _progress(order: ClientOrder, lines: list[ClientOrderLine], courses: dict[int, list[Course]],
              handovers: list[OrderDelivery], stored: list[dict]) -> dict:
    """One order's progress, from its records already read."""
    line_ids = [line.line_id for line in lines]
    basis, min_days = order.delivered_basis, order.delivered_min_days

    records: dict[int, list[dict]] = {line_id: [] for line_id in line_ids}
    for line_id, course in ((line_id, course) for line_id in line_ids for course in courses[line_id]):
        records[line_id].append(
            {"kind": course.kind, "record_id": course.record_id, "label": course.label,
             "date": course.on.isoformat() if course.on else None, **classify(course, basis, min_days),
             # The days of the first and second results, for where the line stands (DEC-189).
             "first_check_on": _on(course, 0), "second_check_on": _on(course, 1)})

    # Each record handed over carries its handover.
    handed = {(("transfer", d.transfer_id) if d.transfer_id is not None else ("insemination", d.cycle_id)): d
              for d in handovers}
    labels = {}
    for rows in records.values():
        for r in rows:
            d = handed.get((r["kind"], r["record_id"]))
            r["delivery_id"] = d.delivery_id if d else None
            r["handed_over_on"] = d.delivered_on.isoformat() if d else None
            labels[(r["kind"], r["record_id"])] = r["label"]
    deliveries = []
    for key, d in handed.items():
        person = d.recorded_by
        deliveries.append({"delivery_id": d.delivery_id, "order_id": d.order_id, "kind": key[0], "record_id": key[1],
                           "label": labels.get(key) or f"{key[0].capitalize()} record {key[1]}",
                           "delivered_on": d.delivered_on, "note": d.note,
                           "recorded_by": (person.full_name or person.username) if person else None,
                           "created_at": d.created_at})

    stored_by_line: dict[int, int] = {}
    for embryo in stored:
        if embryo["order_line_id"] in records:
            stored_by_line[embryo["order_line_id"]] = stored_by_line.get(embryo["order_line_id"], 0) + 1

    differences: list[dict] = []
    line_answers = []
    for line in lines:
        rows = records[line.line_id]
        counts = tally(rows, basis)
        where = f"Line {line.line_number}" if line.line_number is not None else f"Line {line.line_id}"
        line_diffs = [d for d in (
            _difference(where, "pregnancies", line.reported_pregnancies, counts["ever_pregnant"]),
            _difference(where, "aborted", line.reported_aborted,
                        counts["lost"] + (counts["delivered_then_lost"] or 0)),
            _difference(where, "pending", line.reported_pending, counts["awaiting"]),
            _difference(where, "embryos in stock", line.reported_embryos_in_stock, stored_by_line.get(line.line_id, 0)),
        ) if d]
        differences += line_diffs
        line_answers.append({"line_id": line.line_id, "progress": counts, "records": rows,
                             "embryos_in_storage": stored_by_line.get(line.line_id, 0),
                             "differences": line_diffs})

    all_rows = [r for line_id in line_ids for r in records[line_id]]
    total = tally(all_rows, basis)
    ordered = order.pregnancies_ordered
    still = max(ordered - total["delivered"], 0) if basis and ordered is not None else None
    # DEC-206 (#12): confirmed beyond the number ordered, and records handed over that are no longer confirmed (a check
    # corrected after the handover). Neither is decided here: the administrators are told.
    beyond = max(total["delivered"] - ordered, 0) if basis and ordered is not None else None
    unconfirmed = [r["label"] for r in all_rows if r.get("delivery_id") is not None and r["state"] != "delivered"]
    order_diffs = [d for d in (
        _difference("Order", "pregnant at the first check", order.reported_first_check,
                    total["pregnant_at_first_check"]),
        _difference("Order", "pregnant at the second check", order.reported_second_check,
                    total["pregnant_at_second_check"]),
        _difference("Order", "remaining", order.reported_remaining, still),
    ) if d]
    return {
        "definition": definition_text(order),
        "definition_missing": None if basis else NO_DEFINITION,
        "ordered": ordered,
        **total,
        "still_to_deliver": still,
        "beyond_order": beyond,
        "handed_not_confirmed": unconfirmed,
        "handed_over": len(handovers),
        "deliveries": deliveries,
        "embryos_in_storage": stored,
        "differences": order_diffs + differences,
        "lines": line_answers,
    }


def embryos_in_storage(db: Session, order: ClientOrder, line_ids: list[int], org_id: int) -> list[dict]:
    """The client's frozen embryos (FR2.56): owned by the order's client or produced for one of its lines."""
    owned = Embryo.owner_client_id == order.client_id
    return [_in_storage(e) for e in _frozen(db, org_id, owned | Embryo.order_line_id.in_(line_ids) if line_ids else owned)]


def _stored(db: Session, orders: list[ClientOrder], lines: dict[int, list[ClientOrderLine]], org_id: int) -> dict[int, list[dict]]:
    """`embryos_in_storage()` of each order, read together."""
    if not orders:
        return {}
    order_of = {line.line_id: order_id for order_id, rows in lines.items() for line in rows}
    owned = Embryo.owner_client_id.in_({o.client_id for o in orders})
    embryos = [(e.owner_client_id, order_of.get(e.order_line_id), _in_storage(e))
               for e in _frozen(db, org_id, owned | Embryo.order_line_id.in_(order_of) if order_of else owned)]
    return {o.order_id: [dict(row) for client_id, order_id, row in embryos if client_id == o.client_id or order_id == o.order_id]
            for o in orders}


def _frozen(db: Session, org_id: int, whose) -> list[Embryo]:
    return (db.query(Embryo).options(joinedload(Embryo.storage_location))
            .filter(Embryo.organization_id == org_id, Embryo.status == "Frozen", whose)
            .order_by(Embryo.storage_end_date, Embryo.embryo_id).all())


def _in_storage(e: Embryo) -> dict:
    today = date.today()
    return {"embryo_id": e.embryo_id, "order_line_id": e.order_line_id, "stage": e.stage, "grade": e.grade,
            "freezing_date": e.freezing_date, "storage_end_date": e.storage_end_date,
            "past_storage_end": bool(e.storage_end_date and e.storage_end_date < today),
            "location": e.storage_location.label if e.storage_location else None}
