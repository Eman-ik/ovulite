"""Counting visits to the public pages, and the administrator's view of them (SRS FR7.34, BR7.34; Phase 7e)."""
from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.models.public_page_visit import PAGES, PublicPageVisit


def count(db: Session, page: str) -> None:
    """One more visit to the page today: an atomic add, so two at once are both counted."""
    today = date.today()
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    db.execute(insert(PublicPageVisit).values(day=today, page=page, visits=1).on_conflict_do_update(
        index_elements=["day", "page"], set_={"visits": PublicPageVisit.visits + 1}))
    db.commit()


def summary(db: Session, date_from: Optional[date], date_to: Optional[date], period: str) -> dict:
    date_to = date_to or date.today()
    date_from = date_from or date_to - timedelta(days=89)
    rows = db.query(PublicPageVisit).filter(PublicPageVisit.day >= date_from, PublicPageVisit.day <= date_to).all()

    def label(day: date) -> str:
        if period == "month":
            return day.strftime("%Y-%m")
        if period == "week":
            year, week, _ = day.isocalendar()
            return f"{year}-W{week:02d}"
        return day.isoformat()

    by_period: dict[str, dict] = defaultdict(lambda: {p: 0 for p in PAGES})
    totals = {p: 0 for p in PAGES}
    for r in rows:
        by_period[label(r.day)][r.page] += r.visits
        totals[r.page] += r.visits
    return {"date_from": date_from, "date_to": date_to, "period": period, "pages": list(PAGES), "totals": totals,
            "rows": [{"period": k, **by_period[k]} for k in sorted(by_period)],
            "note": "Visits to the public pages, counted when a page opens: a visitor who opens it twice counts twice. No "
                    "name, address, browser or identifier of a visitor is stored (BR7.34), so people are not counted. A "
                    "browser that asks not to be tracked is not counted. A visitor is named only in a request they chose "
                    "to send (a sign-up)."}
