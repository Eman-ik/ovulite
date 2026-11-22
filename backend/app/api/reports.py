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
import re
from datetime import date, datetime, timezone

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session, joinedload

from app.api.transfers import _clean_pregnancy_result
from app.auth.dependencies import ADMIN_ROLES, EXPORT_ROLES, require_role
from app.database import get_db
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.opu_session import OPUSession
from app.models.user import User
from app.schemas.et_transfer import decimal_text
from app.models.audit_event import EXPORT_PRODUCED
from app.services import client_report, export_render, report_archive
from app.services.audit import record

router = APIRouter()

DATASETS = {
    "transfers": "Embryo transfers with recipient, donor, sire and outcome",
    "embryos": "Embryo bank with donor, sire, grade and status",
    "opu-sessions": "Ovum pick-up sessions with recovery and oocyte grading",
}


FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value):
    """A text value a spreadsheet would run as a formula, made plain text with a leading apostrophe (FR10.11).

    Numbers are left alone: -3 is a number to a spreadsheet, not a formula.
    """
    if isinstance(value, str) and value.startswith(FORMULA_START):
        return "'" + value
    return value


def _plain(text: str) -> str:
    """A description line that a spreadsheet cannot split into cells or read as a formula."""
    return re.sub(r'[,"\r\n]+', " ", text).strip()


def _description(dataset: str, rows: int, user: User, filters: str, notes: list[str]) -> list[str]:
    """The lines that open the file (FR10.7)."""
    organization = user.organization.name if user.organization else f"organization {user.organization_id}"
    lines = [
        f"Ovulite export: {dataset} - {DATASETS[dataset]}",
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
    sent_to: str = Field(..., min_length=1, max_length=300)


class ExportNote(BaseModel):
    """A table exported on a screen: the file is made in the browser, so the screen says what it exported."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    dataset: str = Field(..., min_length=1, max_length=100)
    rows: int = Field(..., ge=0, le=10_000_000)
    filters: str = Field("", max_length=300)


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
def list_datasets(_current_user: User = Depends(require_role(*EXPORT_ROLES))) -> dict:
    """What can be exported, so the UI offers only real options."""
    return {"datasets": [{"key": k, "description": v} for k, v in DATASETS.items()]}


@router.get("/export/{dataset}")
def export(
    dataset: str,
    request: Request,
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    fmt: Literal["csv", "pdf", "json"] = Query("csv", alias="format"),
    delivery: Literal["file", "json"] = DELIVERY,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*EXPORT_ROLES)),
):
    """Export one dataset as CSV, PDF or JSON (SRS FR10.2), scoped to the caller's organization. Each export is
    recorded in the audit trail with its dataset, format, filters and number of rows (FR10.3)."""
    if dataset not in DATASETS:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            f"Unknown dataset '{dataset}'. Available: {', '.join(DATASETS)}",
        )
    org_id = current_user.organization_id
    stamp = date.today().isoformat()

    def _stream(rows: list[dict], filename: str, description: list[str]):
        """The rows in the format asked for, after recording the export (Phase 4f)."""
        record(db, EXPORT_PRODUCED, actor=current_user, target_type="export", target_id=dataset, request=request,
               detail={"dataset": dataset, "format": fmt, "rows": len(rows),
                       "filters": f"{date_from or ''}..{date_to or ''}"})
        db.commit()
        if fmt == "csv" and delivery == "file":
            return _csv_stream(rows, filename, description)
        base = filename.rsplit(".", 1)[0]
        if fmt == "csv":
            return _deliver(_csv_text(rows, description).encode("utf-8"), "text/csv", filename, delivery, rows=len(rows))
        if fmt == "pdf":
            return _deliver(export_render.as_pdf(f"Ovulite export: {DATASETS[dataset]}", description, rows),
                            "application/pdf", f"{base}.pdf", delivery, rows=len(rows))
        return _deliver(export_render.as_json(dataset, description, rows), "application/json", f"{base}.json",
                        delivery, rows=len(rows))

    def range_text(field: str) -> str:
        if not (date_from or date_to):
            return "none: every record"
        return (f"{field} from {date_from.isoformat() if date_from else 'the first record'} "
                f"to {date_to.isoformat() if date_to else 'the last record'}")

    if dataset == "transfers":
        query = (
            db.query(ETTransfer)
            .options(
                joinedload(ETTransfer.recipient),
                joinedload(ETTransfer.protocol),
                joinedload(ETTransfer.technician),
                joinedload(ETTransfer.embryo).joinedload(Embryo.donor),
                joinedload(ETTransfer.embryo).joinedload(Embryo.sire),
            )
            .filter(ETTransfer.organization_id == org_id)
        )
        if date_from:
            query = query.filter(ETTransfer.et_date >= date_from)
        if date_to:
            query = query.filter(ETTransfer.et_date <= date_to)
        rows = [
            {
                "transfer_id": t.transfer_id,
                "et_number": t.et_number,
                "et_date": t.et_date,
                "farm_location": t.farm_location,
                "recipient_tag": t.recipient.tag_id if t.recipient else None,
                "donor_tag": t.embryo.donor.tag_id if t.embryo and t.embryo.donor else None,
                "sire_name": t.embryo.sire.name if t.embryo and t.embryo.sire else None,
                "embryo_stage": t.embryo.stage if t.embryo else None,
                "embryo_grade": t.embryo.grade if t.embryo else None,
                "fresh_or_frozen": t.embryo.fresh_or_frozen if t.embryo else None,
                "protocol": t.protocol.name if t.protocol else None,
                "technician": t.technician.name if t.technician else None,
                "bc_score": t.bc_score,
                "cl_side": t.cl_side,
                "cl_measure_mm": None if t.cl_measure_mm is None else decimal_text(t.cl_measure_mm),
                # The normalised value, so an export cannot disagree with what
                # the app shows. Raw values that do not resolve become blank.
                "pc1_result": _clean_pregnancy_result(t.pc1_result),
                "pc1_date": t.pc1_date,
            }
            for t in query.order_by(ETTransfer.et_date.desc()).all()
        ]
        return _stream(rows, f"ovulite-transfers-{stamp}.csv", _description(
            dataset, len(rows), current_user, range_text("transfer date"),
            ["Pregnancy results as the app shows them: Pregnant or Open (not pregnant); blank is no result yet",
             "Sorted by transfer date, newest first"]))

    if dataset == "embryos":
        # The date range applies to the embryo's OPU date; an embryo without one is left out of a dated export.
        embryos = db.query(Embryo).options(joinedload(Embryo.donor), joinedload(Embryo.sire)).filter(
            Embryo.organization_id == org_id)
        if date_from:
            embryos = embryos.filter(Embryo.opu_date >= date_from)
        if date_to:
            embryos = embryos.filter(Embryo.opu_date <= date_to)
        rows = [
            {
                "embryo_id": e.embryo_id,
                "donor_tag": e.donor.tag_id if e.donor else None,
                "sire_name": e.sire.name if e.sire else None,
                "opu_date": e.opu_date,
                "stage": e.stage,
                "grade": e.grade,
                "fresh_or_frozen": e.fresh_or_frozen,
                "cane_number": e.cane_number,
                "freezing_date": e.freezing_date,
                "status": e.status,
            }
            for e in embryos.order_by(Embryo.embryo_id.desc()).all()
        ]
        return _stream(rows, f"ovulite-embryos-{stamp}.csv", _description(
            dataset, len(rows), current_user, range_text("OPU date"),
            ["Sorted by embryo id, newest first"]))

    sessions = db.query(OPUSession).options(joinedload(OPUSession.donor)).filter(OPUSession.organization_id == org_id)
    if date_from:
        sessions = sessions.filter(OPUSession.opu_date >= date_from)
    if date_to:
        sessions = sessions.filter(OPUSession.opu_date <= date_to)

    rows = [
        {
            "opu_id": s.opu_id,
            "opu_date": s.opu_date,
            "donor_tag": s.donor_label,
            "pooled": "yes" if s.pooled else "no",
            "farm_location": s.farm_location,
            "total_follicles": s.total_follicles,
            "oocytes_recovered": s.oocytes_recovered,
            "viable_oocytes": s.viable_oocytes,
            "grade_a_oocytes": s.grade_a_oocytes,
            "grade_b_oocytes": s.grade_b_oocytes,
            "grade_c_oocytes": s.grade_c_oocytes,
            "degenerated_oocytes": s.degenerated_oocytes,
        }
        for s in sessions.order_by(OPUSession.opu_date.desc()).all()
    ]
    return _stream(rows, f"ovulite-opu-sessions-{stamp}.csv", _description(
        dataset, len(rows), current_user, range_text("OPU date"),
        ["Sorted by OPU date, newest first"]))
