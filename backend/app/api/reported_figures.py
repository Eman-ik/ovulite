"""What client reports and summary sheets wrote (SRS FR2.50; Phase 4b, migration 046).

Read only: the importer writes them. A figure is a view of the records it describes, never a record of its own, so no
count, rate or progress reads this table; the transfer's page and the client's page show them as reported.
"""
from datetime import date, datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.database import get_db
from app.models.client import Client
from app.models.reported_figure import ReportedFigure
from app.models.user import User

router = APIRouter()
READERS = ("admin", "organization_admin", "embryologist", "veterinarian", "et team", "researcher")


class FigureOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    reported_figure_id: int
    source: str
    source_key: str
    report: Optional[str] = None
    report_date: Optional[date] = None
    client_id: Optional[int] = None
    client_name: Optional[str] = None
    transfer_id: Optional[int] = None
    label: Optional[str] = None
    value_as_written: Optional[str] = None
    fields: Optional[dict] = None
    matches_record: Optional[bool] = None
    differences: Optional[str] = None
    created_at: datetime


@router.get("/", response_model=list[FigureOut])
def list_figures(transfer_id: Optional[int] = Query(None), client_id: Optional[int] = Query(None),
                 source: Optional[Literal["client_report", "summary_sheet"]] = Query(None),
                 limit: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db),
                 user: User = Depends(require_role(*READERS))):
    query = db.query(ReportedFigure).filter(ReportedFigure.organization_id == user.organization_id)
    if transfer_id is not None:
        query = query.filter(ReportedFigure.transfer_id == transfer_id)
    if client_id is not None:
        query = query.filter(ReportedFigure.client_id == client_id)
    if source:
        query = query.filter(ReportedFigure.source == source)
    figures = query.order_by(ReportedFigure.report_date, ReportedFigure.source_key).limit(limit).all()
    names = dict(db.query(Client.client_id, Client.name).filter(
        Client.organization_id == user.organization_id,
        Client.client_id.in_({f.client_id for f in figures if f.client_id}))) if figures else {}
    return [FigureOut.model_validate(f).model_copy(update={"client_name": names.get(f.client_id)}) for f in figures]
