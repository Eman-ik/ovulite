"""The import's own checks (Phase 1 steps 25 and 26): SRS FR2.30, FR2.34, FR2.36, FR2.38, FR2.44.

A slashed date is read only under the format the import declares, never guessed; placeholders read as blank and a
whole number written as 7.0 as 7, while several values, a range or a fraction is refused with the reason; a tag that
differs from a recorded one only in spacing, case or punctuation is flagged and imported only once confirmed; a row
matching a recorded transfer shows its differences and updates it only with a reason, kept as a correction; and the
preview names the records the import would create. Before: dates in ISO only, malformed values left to chance, near
duplicate tags created as new animals, a matching row silently skipped as "duplicate", no side effects shown.
"""
from datetime import date, timedelta

from app.models.et_transfer import ETTransfer
from app.models.record_correction import RecordCorrection
from app.services.canonical_intake import clean_value, parse_date, validate_csv
from tests.et_numbers import next_et_number

HEADERS = "et_number,et_date,recipient_tag,farm_location,embryo_stage,embryo_grade,cl_measure_mm,pc1_date,pc1_result"
MAPPING = {key: key for key in HEADERS.split(",")}
TODAY = date.today()


def _csv(*rows: str) -> str:
    return HEADERS + "\n" + "\n".join(rows) + "\n"


def _preview(client, h, text, **extra):
    body = {"filename": f"checks-{next_et_number()}.csv", "csv_text": text, "mapping": MAPPING,
            "source_type": "real_internal", "source_reference": "Import checks test fixture", **extra}
    response = client.post("/intake/preview", headers=h, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_fr2_34_a_slashed_date_is_read_only_under_the_declared_format():
    assert parse_date("2026-03-04", None) == ("2026-03-04", None)
    assert parse_date("3/4/2026", "day/month") == ("2026-04-03", None)
    assert parse_date("3/4/2026", "month/day") == ("2026-03-04", None)
    assert "declare the import's date format" in parse_date("3/4/2026", None)[1]
    assert "two-digit year" in parse_date("3/4/26", "day/month")[1]
    assert "not a valid date" in parse_date("31/2/2026", "day/month")[1]
    future = (TODAY + timedelta(days=3)).isoformat()
    _, report = validate_csv(_csv(f"1,{future},R1,F,6,1,,,", "2,1999-12-31,R2,F,6,1,,,", "3,04/03/2026,R3,F,6,1,,,"),
                             MAPPING, set(), date_format="day/month")
    errors = {r["row"]: " ".join(r["errors"]) for r in report["rows"]}
    assert "future" in errors[2] and "before 1 January 2000" in errors[3] and errors[4] == ""


def test_fr2_38_malformed_values_are_normalized_only_when_exact():
    assert clean_value("embryo_stage", "N/A") == (None, None)
    assert clean_value("embryo_stage", "-") == (None, None)
    assert clean_value("embryo_stage", "7.0") == ("7", None)
    assert "not a whole number" in clean_value("embryo_stage", "7.5")[1]
    assert "several values" in clean_value("embryo_stage", "7,8")[1]
    assert "range" in clean_value("embryo_stage", "6-7")[1]
    assert "decimal comma" in clean_value("cl_measure_mm", "12,5")[1]
    assert clean_value("cl_measure_mm", "12.5") == ("12.5", None)
    accepted, report = validate_csv(_csv("1,2026-01-05,R1,F,7.0,1,?,,", "2,2026-01-05,R2,F,6-7,1,,,"), MAPPING, set())
    assert [v.embryo_stage for _, v in accepted] == [7] and accepted[0][1].cl_measure_mm is None
    assert "range" in " ".join(next(r for r in report["rows"] if r["row"] == 3)["errors"])


def test_fr2_30_a_near_duplicate_tag_is_flagged_and_imported_only_once_confirmed(client, auth_headers, db_session):
    h = auth_headers
    assert client.post("/recipients/", headers=h, json={"tag_id": "PK-4471", "farm_location": "Farm NT"}).status_code == 201
    preview = _preview(client, h, _csv(f"{next_et_number()},2026-01-05,pk 4471,Farm NT,6,1,,,",
                                       f"{next_et_number()},2026-01-05,R 9,Farm NT,6,1,,,",
                                       f"{next_et_number()},2026-01-05,r9,Farm NT,6,1,,,"))
    flagged = {(f["row"], f["value"]) for f in preview["report"]["near_duplicates"]}
    assert flagged == {(2, "pk 4471"), (3, "R 9"), (4, "r9")}
    path = f"/intake/batches/{preview['batch_id']}/commit"
    refused = client.post(path, headers=h)
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "near_duplicate_tags"
    done = client.post(path, headers=h, json={"confirm_near_duplicates": True})
    assert done.status_code == 200 and done.json()["inserted"] == 3


def test_fr2_36_a_matching_row_shows_its_differences_and_updates_only_with_a_reason(client, auth_headers, db_session):
    h = auth_headers
    cow = client.post("/recipients/", headers=h, json={"tag_id": "MATCH-1", "farm_location": "Farm M"}).json()
    et = next_et_number()
    made = client.post("/transfers/", headers=h, json={"et_number": et, "et_date": "2026-01-10",
                                                        "recipient_id": cow["recipient_id"], "farm_location": "Farm M",
                                                        "pc1_date": "2026-02-20", "pc1_result": "Open"})
    assert made.status_code == 201, made.text
    row = f"{et},2026-01-10,MATCH-1,Farm M,6,1,18.5,2026-02-20,Pregnant"
    first = _preview(client, h, _csv(row))
    assert first["report"]["matches_existing"] == 1 and first["report"]["accepted"] == 0
    (match,) = first["report"]["matching_records"]
    assert {d["field"]: (d["recorded"], d["in_file"], d["updatable"]) for d in match["differences"]} == {
        "cl_measure_mm": (None, 18.5, True), "pc1_result": ("Open", "Pregnant", True)}
    skipped = client.post(f"/intake/batches/{first['batch_id']}/commit", headers=h)
    assert skipped.status_code == 409  # nothing new, nothing chosen to update: nothing overwritten silently

    second = _preview(client, h, _csv(row) + "\n")  # the same row, another file
    updated = client.post(f"/intake/batches/{second['batch_id']}/commit", headers=h,
                          json={"updates": {"2": "the first check was recorded on paper"}})
    assert updated.status_code == 200, updated.text
    assert updated.json()["updated"] == {"2": ["cl_measure_mm", "pc1_result"]}
    db_session.expire_all()
    transfer = db_session.query(ETTransfer).filter(ETTransfer.et_number == et).one()
    assert (transfer.pc1_result, str(transfer.pc1_date)) == ("Pregnant", "2026-02-20")
    kept = {c.field: c.reason for c in db_session.query(RecordCorrection).filter(
        RecordCorrection.record_type == "et_transfer", RecordCorrection.record_id == transfer.transfer_id)}
    assert kept.get("pc1_result") == "the first check was recorded on paper"  # a recorded result changed: a correction


def test_fr2_36_another_recipient_is_shown_and_not_changed_by_an_import(client, auth_headers):
    h = auth_headers
    cow = client.post("/recipients/", headers=h, json={"tag_id": "MATCH-2", "farm_location": "Farm M"}).json()
    et = next_et_number()
    assert client.post("/transfers/", headers=h, json={"et_number": et, "et_date": "2026-01-10",
                                                        "recipient_id": cow["recipient_id"]}).status_code == 201
    preview = _preview(client, h, _csv(f"{et},2026-01-10,OTHER-COW,Farm M,6,1,,,"))
    (match,) = preview["report"]["matching_records"]
    assert {"field": "recipient_tag", "recorded": "MATCH-2", "in_file": "OTHER-COW", "updatable": False} in match["differences"]


def test_fr2_44_the_preview_names_the_records_the_import_would_create(client, auth_headers):
    h = auth_headers
    assert client.post("/donors/", headers=h, json={"tag_id": "SIDE-D-OLD"}).status_code == 201
    headers = HEADERS + ",donor_tag,sire_name,technician_name,protocol_name"
    text = headers + "\n" + f"{next_et_number()},2026-01-05,SIDE-R1,New Farm Z,6,1,,,,SIDE-D-OLD,SIDE-S-NEW,Tech Q,Proto Q\n" \
        + f"{next_et_number()},2026-01-05,SIDE-R2,New Farm Z,6,1,,,,SIDE-D-NEW,SIDE-S-NEW,Tech Q,Proto Q\n"
    mapping = {key: key for key in headers.split(",")}
    response = client.post("/intake/preview", headers=h, json={
        "filename": "side.csv", "csv_text": text, "mapping": mapping, "source_type": "real_internal",
        "source_reference": "Import checks test fixture"})
    creates = response.json()["report"]["creates"]
    assert creates["recipients"] == {"count": 2, "names": ["SIDE-R1 (New Farm Z)", "SIDE-R2 (New Farm Z)"]}
    assert creates["donors"] == {"count": 1, "names": ["SIDE-D-NEW"]}  # the recorded donor is not new
    assert creates["sires"]["names"] == ["SIDE-S-NEW"] and creates["farms"]["names"] == ["New Farm Z"]
    assert creates["technicians"]["names"] == ["Tech Q"] and creates["protocols"]["names"] == ["Proto Q"]


def test_fr2_30_on_entry_a_near_duplicate_tag_is_asked_about_never_merged(client, auth_headers):
    h = auth_headers
    assert client.post("/recipients/", headers=h, json={"tag_id": "PK-4471"}).status_code == 201
    refused = client.post("/recipients/", headers=h, json={"tag_id": "pk 4471"})
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "near_duplicate_tag" and refused.json()["detail"]["matches"] == ["PK-4471"]
    confirmed = client.post("/recipients/", headers=h, json={"tag_id": "pk 4471"}, params={"confirm_near_duplicate": True})
    assert confirmed.status_code == 201  # another animal, recorded as written
    assert client.post("/donors/", headers=h, json={"tag_id": "D-77"}).status_code == 201
    assert client.post("/donors/", headers=h, json={"tag_id": "d77"}).status_code == 409
    assert client.post("/donors/", headers=h, json={"tag_id": "D-78"}).status_code == 201  # a different tag
