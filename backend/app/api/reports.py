"""Data export.

Produces a real file. The previous Reports page called nothing at all — it
ran a `setTimeout`, fired a confetti animation and told the user "Your report
has been downloaded successfully" while producing no file, which is worse than
having no export button because it teaches people the export works.

CSV rather than PDF for the datasets: the rows here are what someone actually wants to analyse or hand to a vet.
The client report (FR10.14, DEC-107 step 8) is the exception: it goes to a client, who reads it rather than
analyses it, so it comes as PDF as well as CSV, both from the same content (app/services/client_report.py).

PLAN step 2.6. Every file opens with lines beginning "#" that say what it is: the dataset, when it was made and by
whom, the organization, the filters, the number of rows and how values are written (SRS FR10.7). A text cell that
begins with =, +, - or @ (or a tab or carriage return) gets a leading apostrophe, so a spreadsheet shows it as text
instead of running it as a formula (FR10.11). Read the file with `pandas.read_csv(path, comment="#")`; the first
column of every dataset is a number, so no data line starts with "#".
"""

import base64
import csv
import io
from datetime import date, datetime, timezone

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, EXPORT_ROLES, names_hidden, require_role
from app.database import get_db
from app.schemas.rules import PlainText, Written
from app.models.user import User
from app.models.audit_event import EXPORT_PRODUCED
from app.services import client_report, export_render, report_archive, report_datasets
from app.services.export_render import FORMULA_START, _plain, safe_cell  # noqa: F401
from app.services.audit import record

router = APIRouter()












def _description(dataset: str, rows: int, user: User, filters: str, notes: list[str]) -> list[str]:
    """The lines that open the file (FR10.7)."""
    organization = user.organization.name if user.organization else f"organization {user.organization_id}"
    lines = [
        f"Ovulite export: {dataset} - {report_datasets.DATASETS[dataset].description}",
        f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} (UTC) by {user.username} ({user.role})",
        f"Source: the Ovulite database of {organization}",
        f"Filters: {filters}",
        f"Rows: {rows}",
        *notes,
        "Text that begins with = + - or @ starts with an apostrophe so a spreadsheet does not run it as a formula",
    ]
    return [_plain(line) for line in lines]


def _csv_text(rows: list[dict], description: list[str]) -> str:
    """The CSV: the description lines, then the rows. An empty result still says so in the file, so a zero-row export
    is visibly empty rather than an unreadable file."""
    buffer = io.StringIO()
    for line in description:
        buffer.write(f"# {line}\n")
    if rows:
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows({key: safe_cell(value) for key, value in row.items()} for row in rows)
    else:
        buffer.write("no_rows_matched\n")
    return buffer.getvalue()


def _csv_stream(rows: list[dict], filename: str, description: list[str]) -> StreamingResponse:
    return StreamingResponse(
        iter([_csv_text(rows, description)]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


DELIVERY = Query("file", description='"file" answers with the file itself; "json" with {filename, media_type, '
                                     'content_base64}, for the app\'s own button (see _client_report)')


def _deliver(content: bytes, media: str, name: str, delivery: str, **extra):
    if delivery == "json":
        # A download manager can take a PDF answer away from the page that asked for it: Internet Download Manager,
        # running on the demo laptop, handed the page an empty 204 instead (seen as a CORS "Network Error"), so the
        # button could save nothing (DEC-107 step 8). No download manager touches a JSON answer.
        return {"filename": name, "media_type": media, "content_base64": base64.b64encode(content).decode("ascii"),
                **extra}
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    if "report_id" in extra:
        headers["X-Report-Id"] = str(extra["report_id"])
    return Response(content, media_type=media, headers=headers)


def _client_report(db: Session, user: User, report: dict, fmt: str, delivery: str):
    content = client_report.as_csv(report).encode("utf-8") if fmt == "csv" else client_report.as_pdf(report)
    media = "text/csv" if fmt == "csv" else "application/pdf"
    name = client_report.filename(report, fmt)
    # FR10.15: every report produced is kept as it was produced, so it can be produced again exactly.
    kept = report_archive.keep(db, report, fmt, content, media, name, user)
    db.commit()
    return _deliver(content, media, name, delivery, report_id=kept.report_id, number=kept.number,
                    sha256=kept.sha256)


@router.get("/client/{client_id}")
def client_report_for_client(client_id: int, fmt: Literal["pdf", "csv"] = Query("pdf", alias="format"),
                             delivery: Literal["file", "json"] = DELIVERY,
                             db: Session = Depends(get_db), current_user: User = Depends(require_role(*ADMIN_ROLES))):
    """A client's report (FR10.14): every transfer and insemination of the client or serving its orders, each order's
    progress, the client's frozen embryos and the definitions, as PDF or CSV. Administrators only."""
    return _client_report(db, current_user, client_report.build(db, current_user, client_id=client_id), fmt, delivery)


@router.get("/order/{order_id}")
def client_report_for_order(order_id: int, fmt: Literal["pdf", "csv"] = Query("pdf", alias="format"),
                            delivery: Literal["file", "json"] = DELIVERY,
                            db: Session = Depends(get_db), current_user: User = Depends(require_role(*ADMIN_ROLES))):
    """The report for one order (FR10.14): the records serving it, its progress, the client's embryos in storage."""
    return _client_report(db, current_user, client_report.build(db, current_user, order_id=order_id), fmt, delivery)


# ── A client's history: orders, linked records, every report produced or sent (SRS FR10.15) ─────────────────────

class ReportSent(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    sent_to: Written = Field(..., min_length=1, max_length=300)


class ExportNote(BaseModel):
    """A table exported on a screen: the file is made in the browser, so the screen says what it exported."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    dataset: Written = Field(..., min_length=1, max_length=100)
    rows: int = Field(..., ge=0, le=10_000_000)
    filters: PlainText = Field("", max_length=300)


@router.post("/export-note", status_code=status.HTTP_201_CREATED)
def export_note(payload: ExportNote, request: Request, db: Session = Depends(get_db),
                current_user: User = Depends(require_role(*EXPORT_ROLES))) -> dict:
    """SRS FR10.3 (Phase 4f): a screen's table export is recorded in the audit trail like a server export. The
    route can only add that one kind of entry; nothing reads, changes or removes the trail through it."""
    record(db, EXPORT_PRODUCED, actor=current_user, target_type="export", target_id=payload.dataset, request=request,
           detail={"dataset": payload.dataset, "format": "csv", "rows": payload.rows, "filters": payload.filters,
                   "made_on": "screen"})
    db.commit()
    return {"recorded": True}


@router.get("/client/{client_id}/history")
def client_history(client_id: int, db: Session = Depends(get_db),
                   current_user: User = Depends(require_role(*ADMIN_ROLES))) -> dict:
    """The client's orders, the records linked to it and every report produced for it or its orders, newest first,
    with who produced each, when, the release that built it and whether it was sent. Administrators only."""
    return report_archive.history(db, client_id, current_user, client_report.build(db, current_user, client_id=client_id))


@router.get("/kept/{report_id}")
def kept_report(report_id: int, delivery: Literal["file", "json"] = DELIVERY, db: Session = Depends(get_db),
                current_user: User = Depends(require_role(*ADMIN_ROLES))):
    """A report exactly as it was produced: its stored bytes, never a rebuild from today's records (FR10.15)."""
    kept = report_archive.copy(db, report_id, current_user)
    return _deliver(kept.content, kept.media_type, kept.filename, delivery, report_id=kept.report_id,
                    number=kept.number, sha256=kept.sha256)


@router.post("/kept/{report_id}/sent")
def report_sent(report_id: int, payload: ReportSent, db: Session = Depends(get_db),
                current_user: User = Depends(require_role(*ADMIN_ROLES))) -> dict:
    """Record that the report was sent, to whom; who recorded it and when are kept with it (FR10.15)."""
    kept = report_archive.mark_sent(db, report_id, payload.sent_to, current_user)
    db.commit()
    return report_archive.describe(db, [kept])[0]


@router.get("/datasets")
def list_datasets(current_user: User = Depends(require_role(*EXPORT_ROLES))) -> dict:
    """What the requester's role may export (BR10.1), with the date each range applies to and its filters (FR10.5)."""
    return {"datasets": [{"key": d.key, "description": d.description, "date_field": d.date_field,
                          "filters": list(d.filters)} for d in report_datasets.available(current_user)]}


@router.get("/templates")
def list_templates(current_user: User = Depends(require_role(*EXPORT_ROLES))) -> dict:
    """SRS FR10.8: the predefined reports the requester may run, with today's dates for each period."""
    return {"templates": report_datasets.templates_for(current_user)}


@router.get("/history")
def report_history(db: Session = Depends(get_db), current_user: User = Depends(require_role(*EXPORT_ROLES))) -> dict:
    """SRS FR10.9: the reports produced (type, parameters, requester, time): the requester's own, or the organization's
    for an administrator, who also sees how many client reports were corrected after they were sent (FR10.16)."""
    answer = {"exports": report_datasets.history(db, current_user)}
    if current_user.role in ADMIN_ROLES:
        answer["client_reports"] = report_archive.sent_summary(db, current_user)
    return answer


@router.get("/research-export")
def research_export(request: Request, fmt: Literal["csv", "json"] = Query("csv", alias="format"),
                    delivery: Literal["file", "json"] = DELIVERY, db: Session = Depends(get_db),
                    current_user: User = Depends(require_role(*ADMIN_ROLES))):
    """SRS FR10.13: the transfers of clients who consented, for an outside research partner, with client, farm, staff
    and animal identifiers replaced by stable codes. Administrators only; recorded in the audit trail."""
    rows, notes = report_datasets.research_rows(db, current_user)
    description = [_plain(line) for line in [
        "Ovulite research export: transfers of consenting clients with identifiers replaced by stable codes",
        f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} (UTC) by {current_user.username}",
        f"Rows: {len(rows)}", *notes]]
    record(db, EXPORT_PRODUCED, actor=current_user, target_type="export", target_id="research-export", request=request,
           detail={"dataset": "research-export", "format": fmt, "rows": len(rows), "filters": "consenting clients"})
    db.commit()
    name = f"ovulite-research-{date.today().isoformat()}.{fmt}"
    if fmt == "csv":
        return _deliver(_csv_text(rows, description).encode("utf-8"), "text/csv", name, delivery, rows=len(rows))
    return _deliver(export_render.as_json("research-export", description, rows), "application/json", name, delivery,
                    rows=len(rows))


@router.get("/export/{dataset}")
def export(
    dataset: str,
    request: Request,
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    fmt: Literal["csv", "pdf", "json"] = Query("csv", alias="format"),
    delivery: Literal["file", "json"] = DELIVERY,
    template: str | None = Query(None, max_length=60),
    farm: str | None = Query(None, max_length=200),
    client_id: int | None = Query(None),
    donor_id: int | None = Query(None),
    sire_id: int | None = Query(None),
    technician_id: int | None = Query(None),
    status_filter: str | None = Query(None, alias="status", max_length=40),
    result: str | None = Query(None, max_length=40),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*EXPORT_ROLES)),
):
    """Export one dataset as CSV, PDF or JSON (SRS FR10.1, FR10.2), only for a role that may read it (BR10.1), within
    the caller's organization, by date range and the dataset's own filters (FR10.5). Each export is recorded in the
    audit trail with its dataset, format, filters, template and number of rows (FR10.3, FR10.9)."""
    spec = report_datasets.DATASETS.get(dataset)
    if spec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"Unknown dataset '{dataset}'. Available: {', '.join(report_datasets.DATASETS)}")
    if not report_datasets.may_read(current_user, dataset):
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Your role does not read the {dataset} report (SRS BR10.1).")
    # DEF-04 (Chapter 5, Unit 10.2): a range that ends before it starts is refused, as the case search refuses it.
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The date range ends before it starts.")
    chosen = None
    if template is not None:
        chosen = report_datasets.TEMPLATES.get(template)
        if chosen is None or chosen.dataset != dataset:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"No {dataset} template is called '{template}'.")
    given = {"farm": farm, "client_id": client_id, "donor_id": donor_id, "sire_id": sire_id,
             "technician_id": technician_id, "status": status_filter, "result": result}
    filters = report_datasets.check_filters(spec, {k: v for k, v in given.items() if v not in (None, "")})
    if "farm" in filters and names_hidden(current_user):
        raise HTTPException(403, "Reports are not filtered by farm in the researcher's view (DEC-146).")
    reader = {"user": current_user} if spec.for_user else {}
    rows, notes = spec.build(db, current_user.organization_id, date_from, date_to, filters, **reader)
    applied = report_datasets.filters_text(spec, date_from, date_to, filters)
    if chosen is not None:
        notes = [f"Template: {chosen.title}", *notes]
    description = _description(dataset, len(rows), current_user, applied, notes)
    record(db, EXPORT_PRODUCED, actor=current_user, target_type="export", target_id=dataset, request=request,
           detail={"dataset": dataset, "format": fmt, "rows": len(rows), "filters": applied,
                   "template": chosen.key if chosen else None})
    db.commit()
    filename = f"ovulite-{dataset}-{date.today().isoformat()}.csv"
    if fmt == "csv" and delivery == "file":
        return _csv_stream(rows, filename, description)
    base = filename.rsplit(".", 1)[0]
    if fmt == "csv":
        return _deliver(_csv_text(rows, description).encode("utf-8"), "text/csv", filename, delivery, rows=len(rows))
    if fmt == "pdf":
        return _deliver(export_render.as_pdf(f"Ovulite export: {spec.description}", description, rows),
                        "application/pdf", f"{base}.pdf", delivery, rows=len(rows))
    return _deliver(export_render.as_json(dataset, description, rows), "application/json", f"{base}.json",
                    delivery, rows=len(rows))
