"""A file already imported is warned about and stopped unless the user confirms (SRS FR2.35; Phase 2 step 27).

Before: a repeat of a committed file was refused with no way to confirm it (the unique constraint on the checksum),
and a ZIP uploaded twice was stored twice without a word. Now the refusal names the earlier import (file, status, date,
who), a confirmed repeat is its own batch naming the one it repeats, and rows already recorded are never imported
twice; an open preview of the same file is still reused, and the database keeps one open preview per file.
"""
import io
import zipfile

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.et_transfer import ETTransfer
from app.models.intake_batch import IntakeBatch
from app.models.organization import Organization
from app.services.data_intake import DataIntakeService
from tests.et_numbers import next_et_number

HEADERS = "et_number,et_date,recipient_tag,farm_location,embryo_stage,embryo_grade"
MAPPING = {key: key for key in HEADERS.split(",")}


def _body(text: str) -> dict:
    return {"filename": "repeat.csv", "csv_text": text, "mapping": MAPPING, "source_type": "real_internal",
            "source_reference": "Repeat import test fixture"}


def _file() -> str:
    return HEADERS + "\n" + f"{next_et_number()},2026-01-05,REP-1,Farm R,6,1\n" + \
        f"{next_et_number()},2026-01-06,REP-2,Farm R,6,1\n"


def test_a_committed_file_is_stopped_and_imported_again_only_when_confirmed(client, auth_headers, db_session):
    h, text = auth_headers, _file()
    first = client.post("/intake/preview", headers=h, json=_body(text))
    assert first.status_code == 201, first.text
    first_id = first.json()["batch_id"]
    assert first.json()["report"].get("repeat_of") is None
    assert client.post(f"/intake/batches/{first_id}/commit", headers=h).json()["inserted"] == 2
    transfers = db_session.query(ETTransfer).count()

    stopped = client.post("/intake/preview", headers=h, json=_body(text))
    assert stopped.status_code == 409
    detail = stopped.json()["detail"]
    assert detail["code"] == "repeat_file" and detail["batch_id"] == first_id and detail["status"] == "committed"
    assert detail["filename"] == "repeat.csv" and detail["imported_by"] and detail["imported_at"]
    assert "imported before" in detail["message"] and "FR2.35" in detail["message"]
    assert db_session.query(IntakeBatch).filter_by(checksum=db_session.get(IntakeBatch, first_id).checksum).count() == 1

    confirmed = client.post("/intake/preview?confirm_repeat=true", headers=h, json=_body(text))
    assert confirmed.status_code == 201, confirmed.text
    again = db_session.get(IntakeBatch, confirmed.json()["batch_id"])
    assert again.batch_id != first_id and again.repeat_of == first_id and again.status == "preview"
    report = confirmed.json()["report"]
    assert report["repeat_of"]["batch_id"] == first_id
    assert report["accepted"] == 0 and len(report["matching_records"]) == 2  # recorded rows: shown, not imported
    assert client.post(f"/intake/batches/{again.batch_id}/commit", headers=h).status_code == 409
    assert db_session.query(ETTransfer).count() == transfers
    listed = {b["batch_id"]: b for b in client.get("/intake/batches", headers=h).json()}
    assert listed[again.batch_id]["repeat_of"] == first_id


def test_an_open_preview_of_the_same_file_is_reused_without_a_warning(client, auth_headers):
    h, text = auth_headers, _file()
    first = client.post("/intake/preview", headers=h, json=_body(text))
    second = client.post("/intake/preview", headers=h, json=_body(text))
    assert first.status_code == second.status_code == 201
    assert first.json()["batch_id"] == second.json()["batch_id"]


def test_the_database_keeps_one_open_preview_per_file(db_session, auth_headers):
    org = db_session.query(Organization).first().organization_id
    common = dict(filename="x.csv", raw_csv="a", checksum="c" * 64, source_type="real_internal",
                  source_reference="Database rule test", mapping={}, report={}, created_by="admin",
                  organization_id=org)
    db_session.add(IntakeBatch(batch_id="b" * 36, status="committed", **common))
    db_session.flush()
    db_session.add(IntakeBatch(batch_id="d" * 36, status="preview", repeat_of="b" * 36, **common))
    db_session.flush()  # a committed file and its confirmed repeat may share the checksum
    db_session.add(IntakeBatch(batch_id="e" * 36, status="preview", **common))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def _zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("notes/readme.txt", f"repeat check {next_et_number()}")
    return buffer.getvalue()


def test_a_zip_uploaded_before_is_stopped_unless_confirmed(client, auth_headers, tmp_path, monkeypatch):
    service = DataIntakeService(data_root=tmp_path / "data")
    monkeypatch.setattr("app.api.import_data.intake_service", service)
    content = _zip()
    first = client.post("/import/file", headers=auth_headers, files={"file": ("images.zip", content, "application/zip")})
    assert first.status_code == 200, first.text
    stopped = client.post("/import/file", headers=auth_headers, files={"file": ("images.zip", content, "application/zip")})
    assert stopped.status_code == 409
    detail = stopped.json()["detail"]
    assert detail["code"] == "repeat_file" and detail["filename"] == "images.zip" and detail["imported_by"]
    assert service.earlier_upload(content, 987654) is None  # another organization's upload is not this one's repeat
    confirmed = client.post("/import/file?confirm_repeat=true", headers=auth_headers,
                            files={"file": ("images.zip", content, "application/zip")})
    assert confirmed.status_code == 200, confirmed.text
    other = client.post("/import/file", headers=auth_headers, files={"file": ("images.zip", _zip(), "application/zip")})
    assert other.status_code == 200  # a different file is not a repeat
