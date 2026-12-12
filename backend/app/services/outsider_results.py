"""The programme's results for outsiders (SRS FR7.30–FR7.33, SEC-17, USE-14; demo critical path item 3, DEC-107).

Only totals computed here ever leave: no record, and no client, farm, animal, donor, sire or staff identity
(FR7.32). The definitions are the staff pages' own: the first-check (PC1) rate is pregnant ÷ transfers with a
result, Recheck and no result are awaiting and left out, a transfer lost to follow-up is neither (FR7.23). A group
with fewer than MIN_GROUP transfers with a result is hidden, and when that is not enough, the next smallest groups
are hidden with it so no hidden group can be worked out by subtraction from the shown ones and the total.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Iterable, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.calving_record import CalvingRecord
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.organization import Organization
from app.models.pregnancy_check import PregnancyCheck
from app.models.recipient import Recipient
from app.models.review_flag import ReviewFlag
from app.services.pregnancy_results import normalize_pregnancy_result
from app.services.transfer_labels import FAILED
from app.services.trend_periods import PC1_RESULTS_ARRIVE_WITHIN_DAYS, still_arriving

MIN_GROUP = 20  # FR7.32
CACHE_SECONDS = 900  # PER-9: served from a summary at most 15 minutes old

DEFINITIONS = {
    "transfers": "Embryo transfers performed: an embryo placed in a recipient cow.",
    "first_check_rate": "Of the transfers checked at the first pregnancy check (about 4 to 8 weeks after the "
                        "transfer), the share found pregnant. The counts behind it are shown beside it.",
    "awaiting": "Transfers not checked yet, or to be checked again. They are left out of the rate, never counted as "
                "failures.",
    "lost_to_follow_up": "Transfers whose cow could not be checked (sold, died or moved). Left out of every rate.",
    "retained_rate": "Of the cows pregnant at the first check that were checked again, the share still pregnant at "
                     "the second check.",
    "losses_recorded": "Pregnancies recorded as lost after they were confirmed (a check recording the loss, or an "
                       "abortion).",
    "farms_served": "Farms where at least one transfer was performed.",
    "hidden": f"A group with fewer than {MIN_GROUP} checked transfers is not shown, so no single animal's result can "
              "be seen; another group may be hidden with it so that it cannot be worked out by subtraction.",
    "incomplete": "A recent month whose first checks are still being done; its rate may still change.",
}


@dataclass
class Row:
    et_date: date
    pc1: Optional[str]
    pc2: Optional[str]
    lost: bool
    farm: Optional[str]
    fresh_or_frozen: Optional[str]
    breed: Optional[str]
    transfer_id: int


def organization_id(db: Session) -> Optional[int]:
    """The programme's one organization (DEC-25): the default one, else the first."""
    org = db.query(Organization).filter(Organization.slug == "ovulite-default").first() \
        or db.query(Organization).order_by(Organization.organization_id).first()
    return org.organization_id if org else None


def load_rows(db: Session, org_id: int) -> list[Row]:
    """The transfers outsiders' figures count. A failed transfer (embryo not deposited, DEC-186) placed no embryo,
    so by the page's own definition of a transfer it is none: left out of every figure, never "could not be checked"."""
    rows = (db.query(ETTransfer.transfer_id, ETTransfer.et_date, ETTransfer.pc1_result, ETTransfer.pc2_result,
                     ETTransfer.follow_up_lost_on, ETTransfer.farm_location, Embryo.fresh_or_frozen, Recipient.breed)
            .outerjoin(Embryo, Embryo.embryo_id == ETTransfer.embryo_id)
            .outerjoin(Recipient, Recipient.recipient_id == ETTransfer.recipient_id)
            .filter(ETTransfer.organization_id == org_id, ETTransfer.voided_at.is_(None),
                    ETTransfer.et_date.isnot(None),
                    or_(ETTransfer.follow_up_lost_reason.is_(None), ETTransfer.follow_up_lost_reason != FAILED)))
    return [Row(et_date=r.et_date, pc1=normalize_pregnancy_result(r.pc1_result),
                pc2=normalize_pregnancy_result(r.pc2_result), lost=r.follow_up_lost_on is not None,
                farm=(r.farm_location or "").strip().lower() or None, fresh_or_frozen=r.fresh_or_frozen,
                breed=r.breed, transfer_id=r.transfer_id) for r in rows]


def first_check(rows: Iterable[Row]) -> dict:
    rows = list(rows)
    lost = sum(1 for r in rows if r.lost)
    counted = [r for r in rows if not r.lost]
    with_result = [r for r in counted if r.pc1 in ("Pregnant", "Open")]
    pregnant = sum(1 for r in with_result if r.pc1 == "Pregnant")
    return {"transfers": len(rows), "with_result": len(with_result), "pregnant": pregnant,
            "awaiting": len(counted) - len(with_result), "lost_to_follow_up": lost,
            "rate_pct": round(pregnant / len(with_result) * 100, 1) if with_result else None, "hidden": False}


def hide_small(groups: list[dict], key: str = "first_check") -> list[dict]:
    """Hide groups under MIN_GROUP results, then the next smallest until the hidden ones total MIN_GROUP or more."""
    hidden = [g for g in groups if g[key]["with_result"] < MIN_GROUP]
    visible = sorted((g for g in groups if g[key]["with_result"] >= MIN_GROUP), key=lambda g: g[key]["with_result"])
    while hidden and visible and 0 < sum(g[key]["with_result"] for g in hidden) < MIN_GROUP:
        hidden.append(visible.pop(0))
    for g in hidden:
        g[key].update(pregnant=None, rate_pct=None, hidden=True)
    return groups


def hide_if_small(stats: dict) -> dict:
    if stats["with_result"] < MIN_GROUP:
        stats.update(pregnant=None, rate_pct=None, hidden=True)
    return stats


def months_between(start: date, end: date) -> list[str]:
    months, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        months.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def monthly(rows: list[Row], months: list[str], today: date) -> list[dict]:
    by_month: dict[str, list[Row]] = {m: [] for m in months}
    for r in rows:
        key = f"{r.et_date.year:04d}-{r.et_date.month:02d}"
        if key in by_month:
            by_month[key].append(r)
    out = []
    for m, members in by_month.items():
        stats = first_check(members)
        recent = any(still_arriving(r.et_date, PC1_RESULTS_ARRIVE_WITHIN_DAYS, today) for r in members
                     if r.pc1 not in ("Pregnant", "Open") and not r.lost)
        out.append({"month": m, "first_check": stats, "incomplete": recent})
    return hide_small(out)


def grouped(rows: list[Row], attr: str, label: str) -> list[dict]:
    names = sorted({getattr(r, attr) for r in rows if getattr(r, attr)})
    groups = [{label: n, "first_check": first_check(r for r in rows if getattr(r, attr) == n)} for n in names]
    return hide_small(groups)


def retained(db: Session, rows: list[Row], org_id: int) -> dict:
    """Same animals at both checks: pregnant at the first and with a second result (FR7.23, never two cohorts)."""
    pairs = [r for r in rows if r.pc1 == "Pregnant" and r.pc2 in ("Pregnant", "Open") and not r.lost]
    still = sum(1 for r in pairs if r.pc2 == "Pregnant")
    ids = {r.transfer_id for r in pairs if r.pc2 == "Open"}
    under_review = 0
    if ids:
        under_review = (db.query(func.count(func.distinct(ReviewFlag.transfer_id)))
                        .filter(ReviewFlag.organization_id == org_id, ReviewFlag.kind == "pc1_pregnant_pc2_open",
                                ReviewFlag.status != "Closed", ReviewFlag.transfer_id.in_(ids)).scalar() or 0)
    out = {"pairs": len(pairs), "still_pregnant": still,
           "rate_pct": round(still / len(pairs) * 100, 1) if pairs else None, "hidden": False,
           "not_pregnant_under_review": under_review}
    if len(pairs) < MIN_GROUP:
        out.update(still_pregnant=None, rate_pct=None, hidden=True, not_pregnant_under_review=None)
    return out


def losses_recorded(db: Session, rows: list[Row], org_id: int) -> int:
    ids = {r.transfer_id for r in rows}
    if not ids:
        return 0
    lost_checks = {t for (t,) in db.query(PregnancyCheck.transfer_id).filter(
        PregnancyCheck.organization_id == org_id, PregnancyCheck.result == "Lost", PregnancyCheck.transfer_id.in_(ids))}
    abortions = {t for (t,) in db.query(CalvingRecord.transfer_id).filter(
        CalvingRecord.organization_id == org_id, CalvingRecord.outcome == "Abortion", CalvingRecord.transfer_id.in_(ids))}
    return len(lost_checks | abortions)


# ── The summaries, cached while the records are unchanged (PER-9) ─────────
_CACHE: dict[tuple, tuple[float, dict]] = {}


def _fingerprint(db: Session, org_id: int) -> tuple:
    t = db.query(func.count(ETTransfer.transfer_id), func.max(ETTransfer.updated_at)).filter(
        ETTransfer.organization_id == org_id).one()
    c = db.query(func.count(PregnancyCheck.check_id), func.max(PregnancyCheck.updated_at)).filter(
        PregnancyCheck.organization_id == org_id).one()
    f = db.query(func.count(ReviewFlag.flag_id)).filter(ReviewFlag.organization_id == org_id,
                                                        ReviewFlag.status == "Closed").scalar()
    k = db.query(func.count(CalvingRecord.calving_id)).filter(CalvingRecord.organization_id == org_id).scalar()
    return (tuple(t), tuple(c), f, k)


def cached(db: Session, org_id: int, key: tuple, build) -> dict:
    full = (org_id, key, _fingerprint(db, org_id))
    hit = _CACHE.get(full)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    payload = build()
    if len(_CACHE) > 200:
        _CACHE.clear()
    _CACHE[full] = (time.time(), payload)
    return payload


def public_results(db: Session, months: int) -> dict:
    org_id = organization_id(db)
    if org_id is None:
        return _empty()

    def build():
        rows = load_rows(db, org_id)
        if not rows:
            return _empty()
        through = max(r.et_date for r in rows)
        end = date(through.year, through.month, 1)
        start_month = (end.year * 12 + end.month - 1) - (months - 1)
        start = date(start_month // 12, start_month % 12 + 1, 1)
        return {
            "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "data_through": through.isoformat(),
            "period": {"from_month": start.isoformat()[:7], "to_month": end.isoformat()[:7]},
            "transfers_total": len(rows),
            "farms_served": len({r.farm for r in rows if r.farm}),
            "first_check": hide_if_small(first_check(rows)),
            "monthly": monthly(rows, months_between(start, end), date.today()),
            "fresh_or_frozen": grouped(rows, "fresh_or_frozen", "group"),
            "min_group": MIN_GROUP,
            "definitions": DEFINITIONS,
        }

    return cached(db, org_id, ("public", months), build)


def viewer_results(db: Session, from_month: Optional[str], to_month: Optional[str], breed: Optional[str],
                   fresh_or_frozen: Optional[str]) -> dict:
    org_id = organization_id(db)
    if org_id is None:
        return _empty()

    def build():
        everything = load_rows(db, org_id)
        if not everything:
            return _empty()
        through = max(r.et_date for r in everything)
        first = min(r.et_date for r in everything)
        start = _month(from_month) or date(first.year, first.month, 1)
        end = _month(to_month) or date(through.year, through.month, 1)
        if end < start:
            start, end = end, start
        rows = [r for r in everything if start <= date(r.et_date.year, r.et_date.month, 1) <= end
                and (breed is None or r.breed == breed) and (fresh_or_frozen is None or r.fresh_or_frozen == fresh_or_frozen)]
        return {
            "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "data_through": through.isoformat(),
            "period": {"from_month": start.isoformat()[:7], "to_month": end.isoformat()[:7]},
            "filters": {"breed": breed, "fresh_or_frozen": fresh_or_frozen},
            "breeds": sorted({r.breed for r in everything if r.breed}),
            "transfers_total": len(rows),
            "farms_served": len({r.farm for r in rows if r.farm}),
            "first_check": hide_if_small(first_check(rows)),
            "retained": retained(db, rows, org_id),
            "losses_recorded": losses_recorded(db, rows, org_id),
            "monthly": monthly(rows, months_between(start, end), date.today()),
            "fresh_or_frozen": grouped(rows, "fresh_or_frozen", "group"),
            "by_breed": grouped(rows, "breed", "group"),
            "min_group": MIN_GROUP,
            "definitions": DEFINITIONS,
        }

    return cached(db, org_id, ("viewer", from_month, to_month, breed, fresh_or_frozen), build)


def _month(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    year, month = value.split("-")
    return date(int(year), int(month), 1)


def _empty() -> dict:
    return {"as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"), "data_through": None,
            "period": None, "transfers_total": 0, "farms_served": 0,
            "first_check": {"transfers": 0, "with_result": 0, "pregnant": None, "awaiting": 0, "lost_to_follow_up": 0,
                            "rate_pct": None, "hidden": True},
            "monthly": [], "fresh_or_frozen": [], "min_group": MIN_GROUP, "definitions": DEFINITIONS}
