"""Possible reasons: what stands out in the records of a transfer that did not end in a pregnancy (DEC-205).

Two kinds of transfer are read: one not pregnant at the first check (Open, as `outcome_counts.first_check` counts it),
and one pregnant at the first check that was lost later (a loss between entered checks, `pregnancy_course.lost_between`,
or a calving recorded as a stillbirth or an abortion). What stands out is only ever one of three things, and never
called the cause:

* a rule the transfer breaks: the warnings every transfer answer carries (`field_checks.transfer_warnings`);
* a group it belongs to whose rate is clearly worse than the programme's: its whole 95% Wilson interval on the wrong
  side of the programme's rate, with ``SMALL_GROUP`` results or more (the same test as the charts' `verdict()`);
* its technician's group, the same way, for administrators only and worded "worth reviewing" (DEC-143): a person is
  never called better or worse, and only administrators filter by one.

Every transfer is compared with every transfer of the organization (the owner's choice, 27 December): on the demo that
mixes the workbook's records with the generated ones. The groups are worked out once from the records and kept until
a record changes (the audit trail's highest id, as `order_handoffs.steps`); nothing is stored. What is not recorded is
named, never guessed.
"""
from __future__ import annotations

import copy
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.audit_event import AuditEvent
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.services import field_checks, one_history, pregnancy_course
from app.services.comparisons import CL_BANDS, TECHNICIAN_MIN_RESULTS, wilson
from app.services.pregnancy_results import OPEN, PREGNANT, normalize_pregnancy_result
from app.services.transfer_labels import et_label

SMALL_GROUP = 20  # SMALL_SAMPLE in lib/chartPalette.ts: fewer results are never compared
CHANCE_SHARE = 0.025  # one side of a 95% interval: the share of groups that would look clearly worse by chance alone
LOSSES = ("Stillbirth", "Abortion")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")
KINDS = {"open": "Not pregnant at the first check", "lost": "Pregnant at the first check, lost later"}
TECHNICIAN = "technician"

# (key, label): the facts compared, in the order a person reads them. The technician's is the administrators' only.
FACTORS = (
    ("embryo", "Embryo"), ("stage", "Embryo stage"), ("medium", "Culture medium"), ("semen", "Semen"),
    ("sire", "Sire"), ("donor", "Donor"), ("cl", "CL size"), ("bcs", "Body condition"),
    ("heat_observed", "Heat observed"), ("heat_day", "Heat day"), ("protocol", "Protocol"),
    ("breed", "Recipient breed"), ("farm", "Farm"), ("month", "Month of transfer"), (TECHNICIAN, "ET technician"),
)
LABELS = dict(FACTORS)

_CACHE_SECONDS = 300
_cache: dict[int, tuple[object, float, "_Model"]] = {}
_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


@dataclass
class _Row:
    transfer_id: int
    label: str
    et_date: object
    farm: Optional[str]
    recipient: Optional[str]
    embryo_type: Optional[str]
    grade: Optional[int]
    pc1_date: object
    first: Optional[str]          # Pregnant or Open at the first check, else None
    lost: Optional[str]           # how a pregnancy at the first check ended, else None
    followed: bool                # pregnant at the first check and its course known (lost, calved or still pregnant)
    values: dict = field(default_factory=dict)
    rules: list = field(default_factory=list)
    missing: list = field(default_factory=list)

    @property
    def kind(self) -> Optional[str]:
        if self.first == OPEN:
            return "open"
        if self.first == PREGNANT and self.lost:
            return "lost"
        return None


@dataclass
class _Model:
    rows: dict[int, _Row]
    groups: dict[str, dict]       # kind -> {(key, value): group}
    base: dict[str, dict]         # kind -> the programme's rate and the groups compared


# ── Reading the records ──────────────────────────────────────────────────────

def _cl_band(value) -> Optional[str]:
    if value is None:
        return None
    mm = float(value)
    return next(name for low, high, name in CL_BANDS if low <= mm < high)


def _number(value) -> Optional[str]:
    """A quarter-point score or a size as written, without the column's padding zeros (3.25, 3, 2.5)."""
    if value is None:
        return None
    text = f"{float(value):.2f}".rstrip("0").rstrip(".")
    return text


def _semen(batch: Optional[IVFBatch]) -> Optional[str]:
    if batch is None or not batch.semen_type:
        return None
    if batch.semen_type == "Sexed" and batch.sorted_sex in ("Female", "Male"):
        return f"Sexed ({batch.sorted_sex.lower()})"
    return batch.semen_type


def _course(t: ETTransfer) -> tuple[Optional[str], bool]:
    """How a pregnancy at the first check went on: (the loss, or None; whether its course is known)."""
    checks = [(c.check_date, c.result) for c in t.pregnancy_checks]
    calving = t.calving_record
    if pregnancy_course.lost_between(checks):
        return "Lost between checks", True
    if calving is not None and calving.outcome in LOSSES:
        return calving.outcome, True
    if calving is not None:
        return None, True
    dated = sorted((c for c in checks if c[0] is not None), key=lambda c: c[0])
    first_pregnant = next((when for when, result in dated if result == PREGNANT), None)
    later = any(result == PREGNANT and when > first_pregnant for when, result in dated) if first_pregnant else False
    return None, later


def _row(t: ETTransfer, people: dict, media: dict) -> _Row:
    embryo = t.embryo
    batch = embryo.ivf_batch if embryo is not None else None
    first = None
    if t.follow_up_lost_on is None:
        result = normalize_pregnancy_result(t.pc1_result)
        first = result if result in (PREGNANT, OPEN) else None
    lost, followed = _course(t) if first == PREGNANT else (None, False)
    sire = (embryo.sire if embryo is not None and embryo.sire is not None else (batch.sire if batch is not None else None))
    farm = t.farm.name if t.farm is not None else (t.farm_location or None)
    values = {
        "embryo": embryo.fresh_or_frozen if embryo is not None else None,
        "stage": str(embryo.stage) if embryo is not None and embryo.stage is not None else None,
        "medium": one_history.medium_name(batch.culture_media, media) if batch is not None else None,
        "semen": _semen(batch),
        "sire": sire.name if sire is not None else None,
        "donor": embryo.donor.tag_id if embryo is not None and embryo.donor is not None else None,
        "cl": _cl_band(t.cl_measure_mm),
        "bcs": _number(t.bc_score),
        "heat_observed": None if t.heat_observed is None else ("Yes" if t.heat_observed else "No"),
        "heat_day": str(t.heat_day) if t.heat_day is not None else None,
        "protocol": t.protocol.name if t.protocol is not None else None,
        "breed": t.recipient.breed if t.recipient is not None and t.recipient.breed else None,
        "farm": farm,
        "month": MONTHS[t.et_date.month - 1] if t.et_date else None,
        TECHNICIAN: people[t.technician_id].name if t.technician_id in people else None,
    }
    missing = [name for name, value in (("embryo", embryo), ("CL size", t.cl_measure_mm), ("body condition", t.bc_score),
                                        ("heat day", t.heat_day), ("first check's date", t.pc1_date)) if value is None]
    return _Row(t.transfer_id, et_label(t), t.et_date, farm, t.recipient.tag_id if t.recipient is not None else None,
                embryo.fresh_or_frozen if embryo is not None else None, embryo.grade if embryo is not None else None,
                t.pc1_date, first, lost, followed, values, field_checks.transfer_warnings(t), missing)


def _groups(rows: list[_Row], kind: str) -> tuple[dict, dict]:
    """Each factor value's rate with its interval and verdict, and the programme's own rate. For "open" the rate is
    pregnant at the first check (as every screen shows it); for "lost" it is lost after a pregnant first check."""
    if kind == "open":
        population = [r for r in rows if r.first in (PREGNANT, OPEN)]
        hit = lambda r: r.first == PREGNANT
    else:
        population = [r for r in rows if r.followed]
        hit = lambda r: r.lost is not None
    k_all, n_all = sum(hit(r) for r in population), len(population)
    programme = k_all / n_all if n_all else None
    counts: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])
    for r in population:
        for key, value in r.values.items():
            if value is not None:
                counts[(key, value)][0] += hit(r)
                counts[(key, value)][1] += 1
    out, tested = {}, {"all": 0, "worse_all": 0, "staff": 0, "worse_staff": 0}
    for (key, value), (k, n) in counts.items():
        low, high = wilson(k, n)
        need = TECHNICIAN_MIN_RESULTS if key == TECHNICIAN else SMALL_GROUP
        if n < need or programme is None:
            verdict = "too_few"
        elif (high < programme) if kind == "open" else (low > programme):
            verdict = "worse"
        elif (low > programme) if kind == "open" else (high < programme):
            verdict = "better"
        else:
            verdict = "no_clear_difference"
        if verdict != "too_few":
            tested["all"] += 1
            tested["worse_all"] += verdict == "worse"
            if key != TECHNICIAN:
                tested["staff"] += 1
                tested["worse_staff"] += verdict == "worse"
        out[(key, value)] = {"k": k, "n": n, "rate": _pct(k / n), "low": _pct(low), "high": _pct(high),
                             "verdict": verdict}
    return out, {"k": k_all, "n": n_all, "rate": _pct(programme), **tested}


def _pct(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(value * 100, 1)


def _build(db: Session, org: int) -> _Model:
    transfers = (db.query(ETTransfer)
                 .options(joinedload(ETTransfer.embryo).joinedload(Embryo.ivf_batch).joinedload(IVFBatch.sire),
                          joinedload(ETTransfer.embryo).joinedload(Embryo.sire),
                          joinedload(ETTransfer.embryo).joinedload(Embryo.donor),
                          joinedload(ETTransfer.protocol), joinedload(ETTransfer.recipient), joinedload(ETTransfer.farm),
                          joinedload(ETTransfer.calving_record), selectinload(ETTransfer.pregnancy_checks))
                 .filter(ETTransfer.organization_id == org).all())
    people = one_history.operators(db, org)
    media = one_history.media(db, org)
    rows = {t.transfer_id: _row(t, people, media) for t in transfers}
    groups, base = {}, {}
    for kind in KINDS:
        groups[kind], base[kind] = _groups(list(rows.values()), kind)
    return _Model(rows, groups, base)


def _model(db: Session, org: int) -> _Model:
    key = db.query(func.max(AuditEvent.audit_id)).scalar()
    with _locks_guard:
        lock = _locks.setdefault(org, threading.Lock())
    with lock:
        hit = _cache.get(org)
        if hit and hit[0] == key and time.monotonic() - hit[1] < _CACHE_SECONDS:
            return hit[2]
        model = _build(db, org)
        _cache[org] = (key, time.monotonic(), model)
        return model


# ── Answers ─────────────────────────────────────────────────────────────────

def _stands_out(model: _Model, row: _Row, admin: bool) -> list[dict]:
    kind = row.kind
    items = [{"type": "rule", "key": "rule", "label": "Rule", "value": text, "group": None} for text in row.rules]
    for key, label in FACTORS:
        if key == TECHNICIAN and not admin:
            continue
        value = row.values.get(key)
        group = model.groups[kind].get((key, value)) if value is not None else None
        if group and group["verdict"] == "worse":
            items.append({"type": "review" if key == TECHNICIAN else "group", "key": key, "label": label,
                          "value": value, "group": group})
    return items


def _base(model: _Model, kind: str, admin: bool) -> dict:
    b = model.base[kind]
    tested, worse = (b["all"], b["worse_all"]) if admin else (b["staff"], b["worse_staff"])
    return {"k": b["k"], "n": b["n"], "rate": b["rate"], "groups_compared": tested, "groups_worse": worse,
            "by_chance": round(tested * CHANCE_SHARE, 1)}


def for_transfer(db: Session, org: int, transfer_id: int, admin: bool) -> dict:
    """What stands out on one transfer, with everything recorded on it against the programme."""
    model = _model(db, org)
    row = model.rows.get(transfer_id)
    if row is None:
        raise HTTPException(404, "Transfer not found")
    kind = row.kind
    if kind is None:
        return {"transfer_id": transfer_id, "et_label": row.label, "kind": None, "kind_text": None, "items": [],
                "facts": [], "missing": [], "grade": None, "base": None, "quiet": None, "lost_as": None}
    facts = []
    for key, label in FACTORS:
        if key == TECHNICIAN and not admin:
            continue
        value = row.values.get(key)
        facts.append({"key": key, "label": label, "value": value,
                      "group": model.groups[kind].get((key, value)) if value is not None else None})
    same = [r for r in model.rows.values() if r.kind == kind]
    quiet = sum(1 for r in same if not _stands_out(model, r, admin))
    return {"transfer_id": transfer_id, "et_label": row.label, "kind": kind, "kind_text": KINDS[kind],
            "lost_as": row.lost, "items": _stands_out(model, row, admin), "facts": facts, "missing": row.missing,
            "grade": row.grade, "base": _base(model, kind, admin), "quiet": {"count": quiet, "of": len(same)}}


def listing(db: Session, org: int, admin: bool, kind: str, stands_out: Optional[str], farm: Optional[str]) -> dict:
    """Every transfer of one kind with what stands out on it, and the groups clearly worse. `stands_out` is "none",
    "rule" or "<key>:<value>"; a technician's is for administrators only (403), as filtering by a person is."""
    if kind not in KINDS:
        raise HTTPException(422, f"kind must be one of: {', '.join(KINDS)}")
    if stands_out and stands_out.split(":", 1)[0] == TECHNICIAN and not admin:
        raise HTTPException(403, "Only administrators look at transfers by technician")
    model = _model(db, org)
    rows = sorted((r for r in model.rows.values() if r.kind == kind), key=lambda r: (r.et_date, r.transfer_id))
    out, tally = [], defaultdict(int)
    for r in rows:
        items = _stands_out(model, r, admin)
        for i in items:
            tally[(i["key"], i["value"]) if i["type"] != "rule" else ("rule", None)] += 1
        if farm and r.farm != farm:
            continue
        if stands_out == "none" and items:
            continue
        if stands_out == "rule" and not any(i["type"] == "rule" for i in items):
            continue
        if stands_out not in (None, "", "none", "rule") and not any(
                f"{i['key']}:{i['value']}" == stands_out for i in items if i["type"] != "rule"):
            continue
        out.append({"transfer_id": r.transfer_id, "et_label": r.label, "et_date": r.et_date, "farm": r.farm,
                    "recipient": r.recipient, "embryo": r.embryo_type, "lost_as": r.lost, "missing": r.missing,
                    "items": [{"type": i["type"], "key": i["key"], "label": i["label"], "value": i["value"]}
                              for i in items]})
    worse = [{"key": key, "label": LABELS[key], "value": value, "transfers": tally[(key, value)],
              "review": key == TECHNICIAN, "group": copy.deepcopy(group)}
             for (key, value), group in model.groups[kind].items()
             if group["verdict"] == "worse" and (admin or key != TECHNICIAN) and tally[(key, value)]]
    worse.sort(key=lambda g: (-g["transfers"], g["label"], g["value"]))
    farms = sorted({r.farm for r in rows if r.farm})
    return {"kind": kind, "kind_text": KINDS[kind], "base": _base(model, kind, admin), "total": len(rows),
            "rules": tally[("rule", None)], "quiet": sum(1 for r in rows if not _stands_out(model, r, admin)),
            "worse": worse, "farms": farms, "transfers": out}
