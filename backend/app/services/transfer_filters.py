"""The filters the dashboards and the analysis pages share (date range, farm, breed, donor, sire, embryologist, ET technician,
protocol, fresh or frozen), and the transfers they select. Moved here from `app/api/dashboard.py` on 19 December 2026 so that
`/analytics/explore` (DEC-193) filters exactly as the dashboard does: a router never imports another router (MAINT-1).
"""
from dataclasses import dataclass
from datetime import date
from typing import Optional

from fastapi import Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import ADMIN_ROLES, get_current_user
from app.models.donor import Donor
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.user import User
from app.services.record_dates import EARLIEST_RECORD_DATE


@dataclass
class DashboardFilterValues:
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    farm_location: Optional[str] = None
    breed: Optional[str] = None
    donor_id: Optional[int] = None
    sire_id: Optional[int] = None
    embryologist_id: Optional[int] = None
    technician_id: Optional[int] = None
    protocol_id: Optional[int] = None
    fresh_or_frozen: Optional[str] = None


def get_dashboard_filters(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    farm_location: Optional[str] = Query(None, max_length=200),
    breed: Optional[str] = Query(None, max_length=100),
    donor_id: Optional[int] = Query(None),
    sire_id: Optional[int] = Query(None),
    embryologist_id: Optional[int] = Query(None),
    technician_id: Optional[int] = Query(None),
    protocol_id: Optional[int] = Query(None),
    fresh_or_frozen: Optional[str] = Query(None, max_length=20),
    current_user: User = Depends(get_current_user),
) -> DashboardFilterValues:
    # SRS FR7.27: filtering by a technician or embryologist shows that person's rates, so only administrators may (DEC-193 keeps it).
    if (technician_id is not None or embryologist_id is not None) and current_user.role not in ADMIN_ROLES:
        raise HTTPException(403, "Only administrators filter results by staff member (SRS FR7.27, DEC-146).")
    return DashboardFilterValues(
        date_from=date_from, date_to=date_to, farm_location=farm_location, breed=breed,
        donor_id=donor_id, sire_id=sire_id, embryologist_id=embryologist_id,
        technician_id=technician_id, protocol_id=protocol_id, fresh_or_frozen=fresh_or_frozen,
    )


def latest_activity_date(db: Session, org_id: int) -> date:
    """Anchor for the default date range: the most recent ET transfer date on or before today, falling back to
    today's date if the organization has no transfers yet.

    SRS FR7.28 as the owner decided (DEC-87): a record dated in the future never moves the window (QA 1 November:
    one 2031 transfer hid every real record, audit F-03). The window still ends at the latest real record rather
    than at today, or the homepage would look empty whenever the latest activity is months old (true for the
    imported data, which ends in May 2026).
    """
    latest = db.query(ETTransfer.et_date).filter(
        ETTransfer.organization_id == org_id, ETTransfer.et_date <= date.today()
    ).order_by(ETTransfer.et_date.desc()).first()
    return latest[0] if latest else date.today()


def first_activity_date(db: Session, org_id: int, until: date) -> Optional[date]:
    """Start of the default date range: the earliest transfer, OPU session or IVF batch on record (from 1 January
    2000, not after the range's end), so that with no dates chosen the dashboards count the whole programme (DEC-170).
    None when the organization has none of them yet."""
    firsts = [
        db.query(func.min(column)).filter(model.organization_id == org_id, column >= EARLIEST_RECORD_DATE,
                                          column <= until).scalar()
        for model, column in ((ETTransfer, ETTransfer.et_date), (OPUSession, OPUSession.opu_date),
                              (IVFBatch, IVFBatch.ivf_date))
    ]
    firsts = [d for d in firsts if d is not None]
    return min(firsts) if firsts else None


def dashboard_window(db: Session, org_id: int, filters: DashboardFilterValues) -> tuple[date, date]:
    """The chosen dates, or with none chosen the whole programme up to its latest real transfer (DEC-170)."""
    if filters.date_from is not None or filters.date_to is not None:
        return resolve_date_range(filters.date_from, filters.date_to)
    end = latest_activity_date(db, org_id)
    return resolve_date_range(None, None, anchor=end, first=first_activity_date(db, org_id, end))


def resolve_date_range(
    date_from: Optional[date], date_to: Optional[date], anchor: Optional[date] = None, first: Optional[date] = None
) -> tuple[date, date]:
    if (date_from is None) != (date_to is None):
        raise HTTPException(400, "date_from and date_to must be provided together")
    if date_from is None:
        end = anchor or date.today()
        start = first if first is not None and first <= end else end
        return start, end
    if date_from > date_to:
        raise HTTPException(400, "date_from must be before date_to")
    # No record is older than 1 January 2000 (FR4.28), so an earlier start counts the same records. It is moved there so
    # that a half-typed year ("0002-01-02", sent by a date field) never reaches the date arithmetic below (2 December: a
    # 500, and the dashboard said it could not load).
    return max(date_from, EARLIEST_RECORD_DATE), max(date_to, EARLIEST_RECORD_DATE)


def apply_breed(query, donor_id_col, db: Session, org_id: int, breed: Optional[str]):
    if breed:
        subq = db.query(Donor.donor_id).filter(Donor.organization_id == org_id, Donor.breed == breed)
        query = query.filter(donor_id_col.in_(subq))
    return query


def fetch_transfers(db: Session, org_id: int, f: DashboardFilterValues, start: date, end: date) -> list[ETTransfer]:
    q = db.query(ETTransfer).options(
        joinedload(ETTransfer.embryo).joinedload(Embryo.donor),
        joinedload(ETTransfer.embryo).joinedload(Embryo.sire),
        joinedload(ETTransfer.protocol),
        joinedload(ETTransfer.technician),
    ).filter(
        ETTransfer.organization_id == org_id,
        ETTransfer.et_date >= start,
        ETTransfer.et_date <= end,
    )
    if f.farm_location:
        q = q.filter(ETTransfer.farm_location == f.farm_location)
    if f.technician_id:
        q = q.filter(ETTransfer.technician_id == f.technician_id)
    if f.protocol_id:
        q = q.filter(ETTransfer.protocol_id == f.protocol_id)
    if f.fresh_or_frozen:
        subq = db.query(Embryo.embryo_id).filter(
            Embryo.organization_id == org_id, Embryo.fresh_or_frozen == f.fresh_or_frozen
        )
        q = q.filter(ETTransfer.embryo_id.in_(subq))
    if f.donor_id or f.sire_id or f.breed:
        embryo_q = db.query(Embryo.embryo_id).filter(Embryo.organization_id == org_id)
        if f.donor_id:
            embryo_q = embryo_q.filter(Embryo.donor_id == f.donor_id)
        if f.sire_id:
            embryo_q = embryo_q.filter(Embryo.sire_id == f.sire_id)
        embryo_q = apply_breed(embryo_q, Embryo.donor_id, db, org_id, f.breed)
        q = q.filter(ETTransfer.embryo_id.in_(embryo_q))
    return q.all()
