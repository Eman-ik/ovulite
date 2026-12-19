import csv
import hashlib
import io
import uuid
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator, ConfigDict
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import require_data_manager, require_role
from app.database import get_db
from app.models.et_transfer import ETTransfer
from app.models.intake_batch import IntakeBatch, TransferProvenance
from app.models.organization import Organization
from app.models.user import User
from app.models.intake_governance import EmbryoIdentifier, IntakeRevision
from app.services.canonical_intake import (UNIT_FIELDS, CanonicalET, read_csv, repeated_columns, unit_in_header,
                                           validate_csv)
from app.services import import_review, spreadsheet_read, upload_limits
from app.services.case_persistence import persist_case

router = APIRouter()
writer = require_role("admin", "organization_admin", "embryologist", "et team", "veterinarian")


class Preview(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    filename: str = Field(min_length=1, max_length=200)
    csv_text: str = Field(min_length=1, max_length=upload_limits.IMPORT_MAX_BYTES)  # Appendix F, as for a file
    mapping: dict[str, str]
    source_type: Literal["real_internal", "external_collaboration", "public_dataset", "synthetic_demo"]
    source_reference: str = Field(min_length=5, max_length=1000)
    # SRS FR2.34: how the file writes its slashed dates; ISO dates read without it, and no date is ever guessed.
    date_format: Optional[Literal["day/month", "month/day"]] = None
    # Phase 7b (DEC-139): FR2.41 the unit of a CL or BCS column its header does not name; FR2.39 a second column
    # for a field, compared row by row (a repeated column name is compared without being named here).
    units: dict[str, str] = Field(default_factory=dict)
    second_columns: dict[str, str] = Field(default_factory=dict)

    @field_validator("filename", "source_reference", mode="before")
    @classmethod
    def trim_metadata(cls, value):
        return value.strip() if isinstance(value, str) else value


class CommitOptions(BaseModel):
    """What the user decided on the preview: possible duplicate tags confirmed as written (FR2.30), and the rows
    that match a recorded transfer to update, each with its reason (FR2.36). A matching row without one is skipped."""
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    confirm_near_duplicates: bool = False
    updates: dict[str, str] = Field(default_factory=dict)
    # SRS FR2.37: commit nothing unless every row is valid (the default commits the valid rows).
    require_no_errors: bool = False


def _review(db, organization_id, csv_text, mapping, date_format, declared=None):
    """validate_csv with the records it is checked against, and what committing would do (FR2.36, FR2.44)."""
    declared = declared or {}
    existing = {number for number, in db.query(ETTransfer.et_number).filter_by(organization_id=organization_id)}
    accepted, report = validate_csv(csv_text, mapping, existing, embryo_identifiers(db, organization_id), date_format,
                                    import_review.existing_tags(db, organization_id), declared.get("units"),
                                    declared.get("second_columns"))
    report["declared"] = declared  # read again at commit, so the commit checks the rows as the preview did
    matching = report.pop("_matching")
    report["matching_records"] = import_review.matching_rows(db, organization_id, matching, set(mapping))
    report["creates"] = import_review.side_effects(db, organization_id, accepted)
    return accepted, matching, report


class Inspect(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    csv_text: str = Field(min_length=1, max_length=upload_limits.IMPORT_MAX_BYTES)


def org(user):
    if user.organization_id is None:
        raise HTTPException(403, "An organization is required")
    return user.organization_id


def revision(db, batch, user):
    db.flush()
    db.add(IntakeRevision(batch_id=batch.batch_id, organization_id=batch.organization_id, actor=user.username,
                          state={"status": batch.status, "mapping": batch.mapping, "report": batch.report,
                                 "source_type": batch.source_type, "source_reference": batch.source_reference}))


def embryo_identifiers(db, organization_id):
    return {value for value, in db.query(EmbryoIdentifier.identifier).filter_by(organization_id=organization_id)}


@router.post("/inspect")
def inspect(payload: Inspect, user: User = Depends(require_data_manager)):
    org(user)
    try:
        headers, rows = read_csv(payload.csv_text)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return {"headers": headers, "sample": rows[:3], "fields": CanonicalET.model_json_schema()["properties"],
            "required": [key for key, field in CanonicalET.model_fields.items() if field.is_required()],
            # Phase 7b: the columns the file repeats (FR2.39), and the units each CL or BCS column names (FR2.41).
            "repeated_columns": repeated_columns(headers),
            "unit_fields": {key: list(units) for key, units in UNIT_FIELDS.items()},
            "header_units": {h: {key: unit_in_header(key, h) for key in UNIT_FIELDS if unit_in_header(key, h)}
                             for h in headers if any(unit_in_header(key, h) for key in UNIT_FIELDS)}}


ENCODING_QUESTION = "encoding_unconfirmed"


@router.post("/read")
def read_file(file: UploadFile = File(...), encoding: Optional[str] = Form(None), sheet: Optional[str] = Form(None),
              user: User = Depends(require_data_manager)):
    """SRS FR2.42: a .csv, .xlsx or .ods file as the CSV text the import reads; a CSV that is not UTF-8 is a question."""
    org(user)
    data = file.file.read(upload_limits.IMPORT_MAX_BYTES + 1)
    try:
        result = spreadsheet_read.read_upload(file.filename or "", data, encoding, sheet)
    except spreadsheet_read.EncodingQuestion as question:
        raise HTTPException(422, {"code": ENCODING_QUESTION, "message": str(question), "samples": question.samples})
    except spreadsheet_read.ReadRefused as refused:
        raise HTTPException(422, str(refused))
    return {"filename": file.filename, **result}


@router.get("/template")
def template(user: User = Depends(require_data_manager)):
    """SRS FR2.25: a blank import file from the same definition the import checks against."""
    org(user)
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerow(list(CanonicalET.model_fields))
    return {"filename": "ovulite-import-template.csv", "csv_text": out.getvalue(),
            "required": [key for key, field in CanonicalET.model_fields.items() if field.is_required()],
            "units": {key: units[0] for key, units in UNIT_FIELDS.items()}}


REPEAT_FILE = "repeat_file"


def _imported_before(db, organization_id: int, checksum: str) -> Optional[IntakeBatch]:
    """SRS FR2.35: the latest batch of this same file (same SHA-256) that was imported or staged, if any."""
    return (db.query(IntakeBatch)
            .filter(IntakeBatch.organization_id == organization_id, IntakeBatch.checksum == checksum,
                    IntakeBatch.status != "preview")
            .order_by(IntakeBatch.created_at.desc(), IntakeBatch.batch_id).first())


def _repeat(earlier: IntakeBatch) -> dict:
    when = earlier.created_at.date().isoformat() if earlier.created_at else "an unrecorded date"
    return {"batch_id": earlier.batch_id, "filename": earlier.filename, "status": earlier.status,
            "imported_by": earlier.created_by,
            "imported_at": earlier.created_at.isoformat() if earlier.created_at else None}, when


@router.post("/preview", status_code=201)
def preview(payload: Preview, confirm_repeat: bool = False, db: Session = Depends(get_db),
            user: User = Depends(require_data_manager)):
    organization_id = org(user)
    if "new_records" in payload.filename.lower() and payload.source_type != "synthetic_demo":
        raise HTTPException(422, "New_Records sources are quarantined by existing project policy. They may only be retained as synthetic demonstration data.")
    try:
        _, _, report = _review(db, organization_id, payload.csv_text, payload.mapping, payload.date_format,
                               {"units": payload.units, "second_columns": payload.second_columns})
    except ValueError as error:
        raise HTTPException(422, str(error))
    checksum = hashlib.sha256(payload.csv_text.encode()).hexdigest()
    earlier = _imported_before(db, organization_id, checksum)
    if earlier is not None:
        # FR2.35: the same file was imported before. Warn and stop unless the person confirms; the batch then names it.
        repeat, when = _repeat(earlier)
        report["repeat_of"] = repeat
        if not confirm_repeat:
            raise HTTPException(409, {
                "code": REPEAT_FILE, **repeat,
                "message": f"This file was imported before: {earlier.filename}, {earlier.status} on {when} by "
                f"{earlier.created_by}. Rows already recorded are listed as matching records and are not "
                "imported twice. Import it again only if that is intended (SRS FR2.35)."})
    prior = (db.query(IntakeBatch).filter_by(organization_id=organization_id, checksum=checksum, status="preview")
             .with_for_update().first())
    if prior:
        # A failed mapping can be corrected before commit; raw source stays unchanged.
        prior.mapping = payload.mapping
        prior.report = report
        prior.source_type = payload.source_type
        prior.source_reference = payload.source_reference
        revision(db, prior, user)
        db.commit()
        return {"batch_id": prior.batch_id, "report": report, "source_type": prior.source_type}
    batch = IntakeBatch(batch_id=str(uuid.uuid4()), filename=payload.filename, raw_csv=payload.csv_text,
                        checksum=checksum, source_type=payload.source_type,
                        source_reference=payload.source_reference, mapping=payload.mapping, report=report,
                        created_by=user.username, organization_id=organization_id,
                        repeat_of=earlier.batch_id if earlier is not None else None)
    db.add(batch)
    try:
        revision(db, batch, user)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This CSV already has a saved preview. Use import history to review and commit it.")
    return {"batch_id": batch.batch_id, "report": report, "source_type": batch.source_type}


@router.get("/batches")
def batches(db: Session = Depends(get_db), user: User = Depends(require_data_manager)):
    items = db.query(IntakeBatch).filter_by(organization_id=org(user)).order_by(IntakeBatch.created_at.desc()).limit(100).all()
    return [{"batch_id": b.batch_id, "filename": b.filename, "source_type": b.source_type, "source_reference": b.source_reference,
             "checksum": b.checksum, "created_by": b.created_by, "created_at": b.created_at, "status": b.status,
             "repeat_of": b.repeat_of, "report": b.report} for b in items]


def entity(db, model, organization_id, **values):
    row = db.query(model).filter_by(organization_id=organization_id, **values).first()
    if row is None:
        row = model(organization_id=organization_id, **values)
        db.add(row)
        db.flush()
    return row


@router.post("/batches/{batch_id}/commit")
def commit(batch_id: str, options: Optional[CommitOptions] = None, db: Session = Depends(get_db),
           user: User = Depends(require_data_manager)):
    organization_id = org(user)
    # Serialize canonical commits within an organization on PostgreSQL,
    # including different batches carrying overlapping ET numbers.
    db.query(Organization).filter_by(organization_id=organization_id).with_for_update().one()
    batch = db.query(IntakeBatch).filter_by(batch_id=batch_id, organization_id=organization_id).with_for_update().first()
    if batch is None:
        raise HTTPException(404, "Import batch not found")
    if batch.status != "preview":
        raise HTTPException(409, "Batch has already been committed")
    if batch.source_type == "synthetic_demo":
        # The legacy analytics and model pipelines are intentionally untouched.
        # Keep demo rows in staging so those pipelines cannot treat them as observations.
        batch.status = "demo_staged"
        revision(db, batch, user)
        db.commit()
        return {"status": "demo_staged", "inserted": 0, "message": "Synthetic rows retained in staging, excluded from clinical records and scientific evaluation."}
    options = options or CommitOptions()
    accepted, matching, report = _review(db, organization_id, batch.raw_csv, batch.mapping,
                                         (batch.report or {}).get("date_format"), (batch.report or {}).get("declared"))
    if options.require_no_errors and (report["rejected"] or report["duplicate"]):
        raise HTTPException(409, {"code": "rows_not_valid", "message": (
            f"{report['rejected']} rows are refused and {report['duplicate']} repeat a record: nothing was imported, as "
            "asked. Correct the file and validate it again (SRS FR2.37).")})
    import_review.check_confirmed(report, options.confirm_near_duplicates)  # FR2.30
    to_update = [(row, value, import_review.reason_for(options.updates, row)) for row, value in matching]
    to_update = [(row, value, reason) for row, value, reason in to_update if reason]
    if not accepted and not to_update:
        raise HTTPException(409, "No eligible rows remain; records may already exist")
    updated = {}
    try:
        for row, value, reason in to_update:  # FR2.36: only the rows the user chose, each with its reason (FR2.46)
            changed = import_review.apply_update(db, organization_id, row, value, set(batch.mapping), reason, user)
            if changed:
                updated[str(row)] = changed
        for source_row, value in accepted:
            transfer = persist_case(db, value, organization_id, user.username, batch.source_type, batch.source_reference)
            db.add(TransferProvenance(organization_id=organization_id, transfer_id=transfer.transfer_id,
                                      batch_id=batch.batch_id, source_row=source_row, source_type=batch.source_type))
        report["updated"] = updated
        report["skipped_matching"] = [row for row, _ in matching if str(row) not in updated]
        batch.report = report
        batch.status = "committed"
        revision(db, batch, user)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A conflicting record was created. No rows from this batch were committed.")
    return {"status": "committed", "inserted": len(accepted), "updated": updated, "report": report}


@router.get("/schema")
def schema(user: User = Depends(writer)):
    org(user)
    return CanonicalET.model_json_schema()


class ManualInput(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)
    record: CanonicalET
    source_reference: str = Field(min_length=5, max_length=1000)


@router.post("/manual", status_code=201)
def manual(payload: ManualInput, db: Session = Depends(get_db), user: User = Depends(writer)):
    organization_id = org(user)
    db.query(Organization).filter_by(organization_id=organization_id).with_for_update().one()
    if db.query(ETTransfer).filter_by(organization_id=organization_id, et_number=payload.record.et_number).first():
        raise HTTPException(409, "ET number already exists in your organization")
    try:
        transfer = persist_case(db, payload.record, organization_id, user.username, "real_internal", payload.source_reference, action="manual_create")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Conflicting reproductive identifier; no record was created")
    return {"transfer_id": transfer.transfer_id, "source_type": "real_internal"}


@router.get("/batches/{batch_id}/revisions")
def revisions(batch_id: str, db: Session = Depends(get_db), user: User = Depends(require_data_manager)):
    rows = db.query(IntakeRevision).filter_by(batch_id=batch_id, organization_id=org(user)).order_by(IntakeRevision.revision_id).all()
    return [{"revision_id": row.revision_id, "actor": row.actor, "created_at": row.created_at, **row.state} for row in rows]


@router.get("/batches/{batch_id}/source")
def source_csv(batch_id: str, db: Session = Depends(get_db), user: User = Depends(require_data_manager)):
    batch = db.query(IntakeBatch).filter_by(batch_id=batch_id, organization_id=org(user)).first()
    if batch is None:
        raise HTTPException(404, "Import batch not found")
    return Response(batch.raw_csv.encode("utf-8"), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="ovulite-source-{batch.batch_id}.csv"'})
