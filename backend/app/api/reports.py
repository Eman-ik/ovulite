"""Data export.

Produces a real file. The previous Reports page called nothing at all — it
ran a `setTimeout`, fired a confetti animation and told the user "Your report
has been downloaded successfully" while producing no file, which is worse than
having no export button because it teaches people the export works.

CSV rather than PDF: the rows here are what someone actually wants to analyse
or hand to a vet, and a generated PDF would be a second rendering of numbers
that already have a canonical presentation in the app.

PLAN step 2.6. Every file opens with lines beginning "#" that say what it is: the dataset, when it was made and by
whom, the organization, the filters, the number of rows and how values are written (SRS FR10.7). A text cell that
begins with =, +, - or @ (or a tab or carriage return) gets a leading apostrophe, so a spreadsheet shows it as text
instead of running it as a formula (FR10.11). Read the file with `pandas.read_csv(path, comment="#")`; the first
column of every dataset is a number, so no data line starts with "#".
"""

import csv
import io
import re
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, joinedload

from app.api.transfers import _clean_pregnancy_result
from app.auth.dependencies import EXPORT_ROLES, require_role
from app.database import get_db
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.opu_session import OPUSession
from app.models.user import User
from app.schemas.et_transfer import decimal_text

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


def _stream(rows: list[dict], filename: str, description: list[str]) -> StreamingResponse:
    """Serialise rows to CSV after the description lines. An empty result still says so in the file, so a
    zero-row export is visibly empty rather than an unreadable file."""
    buffer = io.StringIO()
    for line in description:
        buffer.write(f"# {line}\n")
    if rows:
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows({key: safe_cell(value) for key, value in row.items()} for row in rows)
    else:
        buffer.write("no_rows_matched\n")
    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/datasets")
def list_datasets(_current_user: User = Depends(require_role(*EXPORT_ROLES))) -> dict:
    """What can be exported, so the UI offers only real options."""
    return {"datasets": [{"key": k, "description": v} for k, v in DATASETS.items()]}


@router.get("/export/{dataset}")
def export(
    dataset: str,
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*EXPORT_ROLES)),
):
    """Export one dataset as CSV, scoped to the caller's organization."""
    if dataset not in DATASETS:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            f"Unknown dataset '{dataset}'. Available: {', '.join(DATASETS)}",
        )
    org_id = current_user.organization_id
    stamp = date.today().isoformat()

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
