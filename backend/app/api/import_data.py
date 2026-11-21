"""Production data-intake endpoints with validation and quarantine gates."""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, get_current_user, require_role
from app.database import get_db
from app.models.user import User
from app.services.data_intake import DATA_ROOT, DataIntakeService

logger = logging.getLogger(__name__)
router = APIRouter()
intake_service = DataIntakeService()


async def _process_upload(file: UploadFile, db: Session, current_user: User, csv_only: bool = False,
                          confirm_repeat: bool = False) -> dict:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Upload must include a filename")
    suffix = Path(file.filename).suffix.lower()
    allowed = {".csv"} if csv_only else {".csv", ".zip"}
    if suffix not in allowed:
        label = "CSV" if csv_only else "CSV or ZIP"
        raise HTTPException(status_code=400, detail=f"Only {label} files are accepted")
    if suffix == ".csv":
        raise HTTPException(status_code=410, detail="CSV uploads now require column mapping and source provenance. Use Data Import (/intake/preview, then commit).")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(content) > 250 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Upload exceeds the 250 MB intake limit")
    earlier = intake_service.earlier_upload(content, current_user.organization_id)
    if earlier is not None and not confirm_repeat:
        # SRS FR2.35: the same file was uploaded before; warn and stop unless the person confirms (?confirm_repeat=true).
        when = (earlier.get("imported_at") or "")[:10] or "an unrecorded date"
        raise HTTPException(status_code=409, detail={
            "code": "repeat_file", **earlier,
            "message": f"This file was uploaded before: {earlier.get('filename')}, {earlier.get('status')} on {when} by "
                       f"{earlier.get('imported_by') or 'an unrecorded user'}. Upload it again only if that is intended "
                       "(SRS FR2.35)."})

    result = intake_service.process(file.filename, content, uploaded_by=current_user.username, organization_id=current_user.organization_id)
    response = result.response()
    response.update({"message": "File quarantined" if result.quarantined else "Validation complete"})
    if result.quarantined:
        return response
    return response


@router.post("/file", status_code=status.HTTP_200_OK, dependencies=[Depends(require_role(*ADMIN_ROLES, "embryologist"))])
async def import_file(file: UploadFile = File(...), confirm_repeat: bool = False, db: Session = Depends(get_db),
                      current_user: User = Depends(get_current_user)):
    """Accept CSV clinical datasets or blastocyst image ZIP archives."""
    return await _process_upload(file, db, current_user, confirm_repeat=confirm_repeat)


@router.post("/csv", status_code=status.HTTP_200_OK, dependencies=[Depends(require_role(*ADMIN_ROLES, "embryologist"))])
async def import_csv(file: UploadFile = File(...), confirm_repeat: bool = False, db: Session = Depends(get_db),
                     current_user: User = Depends(get_current_user)):
    """Backward-compatible CSV-only route using the full validation pipeline."""
    return await _process_upload(file, db, current_user, csv_only=True, confirm_repeat=confirm_repeat)


@router.get("/reports", dependencies=[Depends(require_role(*ADMIN_ROLES, "embryologist"))])
def ingestion_reports(current_user: User = Depends(get_current_user)):
    ledger = DATA_ROOT / "reports" / "ingestion_report.csv"
    if not ledger.exists():
        return {"items": [], "total": 0}
    with ledger.open(encoding="utf-8") as stream:
        items = list(csv.DictReader(stream))
    authorized = []
    for item in items:
        report_id = item.get("intake_id", "")
        if not report_id or not all(c.isalnum() or c == "-" for c in report_id):
            continue
        path = DATA_ROOT / "reports" / f"{report_id}_summary.json"
        if path.exists():
            metadata = json.loads(path.read_text(encoding="utf-8")).get("metadata", {})
            if current_user.organization_id is not None and metadata.get("organization_id") == current_user.organization_id:
                authorized.append(item)
    items = authorized
    items.reverse()
    return {"items": items[:200], "total": len(items)}


@router.get("/reports/{intake_id}", dependencies=[Depends(require_role(*ADMIN_ROLES, "embryologist"))])
def ingestion_report(intake_id: str, current_user: User = Depends(get_current_user)):
    if not all(character.isalnum() or character == "-" for character in intake_id):
        raise HTTPException(status_code=400, detail="Invalid intake identifier")
    path = DATA_ROOT / "reports" / f"{intake_id}_summary.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Ingestion report not found")
    report = json.loads(path.read_text(encoding="utf-8"))
    if current_user.organization_id is None or report.get("metadata", {}).get("organization_id") != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Ingestion report not found")
    return report


@router.post("/seed-from-disk", status_code=status.HTTP_200_OK, dependencies=[Depends(require_role(*ADMIN_ROLES, "embryologist"))])
def seed_from_disk(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    raise HTTPException(status_code=410, detail="Disk seeding has been retired. Import the file through the mapped intake with an explicit source classification.")
