"""Visits to the public pages, counted by page and day (SRS FR7.34, migration 052).

Only the page and the day: no address, browser, account, cookie or identifier is stored (BR7.34), so a visitor cannot be
told from another. A page opened twice counts twice; it is a count of visits, not of people.
"""
from datetime import date

from sqlalchemy import CheckConstraint, Date, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

PAGES = ("home", "results", "login", "signup")


class PublicPageVisit(Base):
    __tablename__ = "public_page_visits"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    page: Mapped[str] = mapped_column(String(20), primary_key=True)
    visits: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    __table_args__ = (CheckConstraint("visits >= 0", name="ck_public_page_visits_visits"),
                      CheckConstraint("page IN ('home', 'results', 'login', 'signup')", name="ck_public_page_visits_page"))
