"""Phase 4b: the import and the records' safeguards (SRS FR2.18, FR2.26, FR2.31, FR2.33, FR2.45 to FR2.50, REL-4,
REL-10, SEC-5, SEC-8; migration 046).

Before: an import read "R" as nothing and "Unknown" heat as a refused row, matched only some categories whatever their
letter case and not DR-7's semen-type spellings; an import file could be 5 MB and 10,000 rows (Appendix F says 20 and
20,000) and an image archive's images were kept with their metadata, at any size.
"""
import io
import zipfile
from datetime import date, timedelta

import pytest
from PIL import Image
from pydantic import ValidationError

from app.services import upload_limits
from app.services.canonical_intake import CanonicalET, read_csv, validate_csv
from app.services.data_intake import DataIntakeService
from tests.et_numbers import next_et_number

TODAY = date.today()


def _day(n):
    return (TODAY - timedelta(days=n)).isoformat()


BASE = {"et_number": 1, "et_date": _day(40), "recipient_tag": "R1", "farm_location": "Farm A", "embryo_stage": 7,
        "embryo_grade": 1}


def _row(**fields):
    return CanonicalET.model_validate({**BASE, **fields})


# ── FR2.18 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_fr2_18_outcome_codes_are_expanded():
    for written, read in (("P", "Pregnant"), ("positive", "Pregnant"), ("O", "Open"), ("Negative", "Open"),
                          ("R", "Recheck"), ("pending", "Recheck"), ("non-pregnant", "Open")):
        assert _row(pc1_result=written, pc1_date=_day(10)).pc1_result == read, written
    with pytest.raises(ValidationError):
        _row(pc1_result="maybe", pc1_date=_day(10))  # never guessed


def test_fr2_18_categories_whatever_their_case_with_dr_7s_synonyms():
    row = _row(fresh_or_frozen="FROZEN", cl_side="left", transfer_side=" Right ", cow_or_heifer="heifer",
               production_method="ivf")
    assert (row.fresh_or_frozen, row.cl_side, row.transfer_side, row.cow_or_heifer, row.production_method) == (
        "Frozen", "Left", "Right", "Heifer", "IVF")
    for written, read in (("Sexed Female", "Sexed"), ("Pre-Sorted for Female", "Sexed"), ("sexed male", "Sexed"),
                          ("CONV", "Conventional"), ("conventional", "Conventional"), ("unknown", "Unknown")):
        assert _row(semen_type=written).semen_type == read, written
    for field, value in (("cl_side", "Lefty"), ("semen_type", "Frozen"), ("production_method", "cloned")):
        with pytest.raises(ValidationError):
            _row(**{field: value})


def test_fr2_18_a_blank_or_unknown_heat_is_unknown_and_text_is_trimmed():
    text = ("et_number,et_date,recipient_tag,farm_location,embryo_stage,embryo_grade,heat_observed\n"
            f"1,{_day(40)},  R-1  ,Farm A,7,1,\n2,{_day(40)},R-2,Farm A,7,1,Unknown\n3,{_day(40)},R-3,Farm A,7,1,Yes\n"
            f"4,{_day(40)},R-4,Farm A,7,1,No\n5,{_day(40)},R-5,Farm A,7,1,not recorded\n")
    mapping = {k: k for k in text.split("\n")[0].split(",")}
    accepted, report = validate_csv(text, mapping, set())
    heat = {value.recipient_tag: value.heat_observed for _, value in accepted}
    assert report["rejected"] == 0, report
    assert heat == {"R-1": None, "R-2": None, "R-3": True, "R-4": False, "R-5": None}  # never No for a blank


def test_fr2_18_the_source_text_is_kept_unchanged(client, auth_headers):
    et = next_et_number()
    text = ("et_number,et_date,recipient_tag,farm_location,embryo_stage,embryo_grade,pc1_result,pc1_date\n"
            f"{et},{_day(40)},  SRC-{et} ,Farm A,7,1,R,\n")
    mapping = {k: k for k in text.split("\n")[0].split(",")}
    preview = client.post("/intake/preview", headers=auth_headers, json={
        "filename": f"source-{et}.csv", "csv_text": text, "mapping": mapping, "source_type": "real_internal",
        "source_reference": "FR2.18 fixture"})
    assert preview.status_code == 201, preview.text
    batch = preview.json()["batch_id"]
    assert client.post(f"/intake/batches/{batch}/commit", headers=auth_headers).status_code == 200
    source = client.get(f"/intake/batches/{batch}/source", headers=auth_headers)
    assert source.status_code == 200 and source.text == text  # as written: the spaces, the "R"
    saved = client.get("/transfers/", headers=auth_headers, params={"et_number": et}).json()["items"][0]
    assert saved["recipient_tag"] == f"SRC-{et}" and saved["pc1_result"] == "Recheck"


# ── FR2.31 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_fr2_31_identifiers_stay_as_written(client, auth_headers):
    et = next_et_number()
    tags = ["2/4", f"00{et % 1000:03d}", "1E5", "12.10"]
    header = "et_number,et_date,recipient_tag,farm_location,embryo_stage,embryo_grade,donor_tag,embryo_identifier\n"
    rows = "".join(f"{et + i},{_day(40)},{tag}-{et},Farm A,7,1,{tag},{tag}-E{et}\n" for i, tag in enumerate(tags))
    mapping = {k: k for k in header.strip().split(",")}
    preview = client.post("/intake/preview", headers=auth_headers, json={
        "filename": f"ids-{et}.csv", "csv_text": header + rows, "mapping": mapping, "source_type": "real_internal",
        "source_reference": "FR2.31 fixture"})
    assert preview.status_code == 201, preview.text
    committed = client.post(f"/intake/batches/{preview.json()['batch_id']}/commit", headers=auth_headers,
                            json={"confirm_near_duplicates": True})
    assert committed.status_code == 200, committed.text
    for i, tag in enumerate(tags):
        saved = client.get("/transfers/", headers=auth_headers, params={"et_number": et + i}).json()["items"][0]
        assert saved["recipient_tag"] == f"{tag}-{et}", saved["recipient_tag"]
        assert saved["donor_tag"] == tag, saved["donor_tag"]
        assert client.get("/transfers/", headers=auth_headers,
                          params={"search": f"{tag}-E{et}"}).json()["total"] == 1  # the embryo's label as written


# ── SEC-8 ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_sec_8_an_import_file_within_appendix_f():
    header = "et_number,et_date\n"
    with pytest.raises(ValueError, match="20 MB"):
        read_csv(header + "1," + "x" * (upload_limits.IMPORT_MAX_BYTES) + "\n")
    with pytest.raises(ValueError, match="20,000"):
        read_csv(header + "".join(f"{i},2026-01-01\n" for i in range(upload_limits.IMPORT_MAX_ROWS + 1)))
    headers, rows = read_csv(header + "".join(f"{i},2026-01-01\n" for i in range(upload_limits.IMPORT_MAX_ROWS)))
    assert len(rows) == upload_limits.IMPORT_MAX_ROWS  # 20,000 is taken (it was 10,000)


def _jpeg_with_exif() -> bytes:
    image = Image.new("RGB", (32, 32), (200, 120, 80))
    exif = Image.Exif()
    exif[0x010F] = "Camera maker"  # Make
    exif[0x0132] = "2026:11:21 09:00:00"  # DateTime
    out = io.BytesIO()
    image.save(out, format="JPEG", exif=exif.tobytes())
    return out.getvalue()


def test_sec_8_an_image_archive_keeps_its_images_without_metadata(client, auth_headers, tmp_path, monkeypatch):
    service = DataIntakeService(data_root=tmp_path / "data")
    monkeypatch.setattr("app.api.import_data.intake_service", service)
    original = _jpeg_with_exif()
    assert Image.open(io.BytesIO(original)).getexif()  # the fixture does carry metadata
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"day7/embryo-{next_et_number()}.jpg", original)
    answer = client.post("/import/file", headers=auth_headers,
                         files={"file": ("images.zip", buffer.getvalue(), "application/zip")})
    assert answer.status_code == 200, answer.text
    kept = [p for p in (tmp_path / "data" / "image_raw").rglob("*") if p.is_file()]
    assert len(kept) == 1
    with Image.open(kept[0]) as stored:
        assert stored.format == "JPEG" and not stored.getexif()  # decoded and saved again without it


def test_sec_8_an_image_over_the_limit_stops_the_archive(client, auth_headers, tmp_path, monkeypatch):
    service = DataIntakeService(data_root=tmp_path / "data")
    monkeypatch.setattr("app.api.import_data.intake_service", service)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("big.jpg", b"\xff\xd8\xff" + b"\x00" * (upload_limits.IMAGE_MAX_BYTES + 1))
        archive.writestr("not-an-image.png", b"plain text")
    answer = client.post("/import/file", headers=auth_headers,
                         files={"file": ("big.zip", buffer.getvalue(), "application/zip")})
    assert answer.status_code == 200 and answer.json()["quarantined"], answer.text
    assert "larger than 10 MB" in answer.json()["summary"]["reason"]
    assert not list((tmp_path / "data").rglob("image_raw/*/*"))
    with zipfile.ZipFile(buffer := io.BytesIO(), "w") as archive:
        archive.writestr("not-an-image.png", b"plain text")
    refused = client.post("/import/file", headers=auth_headers,
                          files={"file": ("text.zip", buffer.getvalue(), "application/zip")})
    assert refused.json()["quarantined"] and "not a readable image" in refused.json()["summary"]["reason"]


def test_sec_8_an_image_over_10_mb_is_refused_before_it_is_read(client, auth_headers):
    answer = client.post("/grade/embryo", headers=auth_headers,
                         files={"image": ("huge.jpg", b"\xff\xd8\xff" + b"\x00" * upload_limits.IMAGE_MAX_BYTES,
                                          "image/jpeg")})
    assert answer.status_code == 413


# ── FR2.26 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def _small_import(et):
    text = f"et_number,et_date,recipient_tag,farm_location,embryo_stage,embryo_grade\n{et},{_day(40)},DM-{et},Farm A,7,1\n"
    return {"filename": f"dm-{et}.csv", "csv_text": text, "mapping": {k: k for k in text.split("\n")[0].split(",")},
            "source_type": "real_internal", "source_reference": "FR2.26 fixture"}


def test_fr2_26_only_administrators_and_data_managers_import(client, auth_headers, db_session, admin_org_id):
    from .two_organizations import add_user, headers, login
    for name, role in (("fr226_lab", "embryologist"), ("fr226_vet", "veterinarian"), ("fr226_res", "researcher"),
                       ("fr226_view", "viewer")):
        add_user(db_session, admin_org_id, name, role)
    db_session.commit()
    lab = headers(login(client, "fr226_lab"))
    assert client.post("/intake/preview", headers=lab, json=_small_import(next_et_number())).status_code == 403
    assert client.get("/intake/batches", headers=lab).status_code == 403
    assert client.get("/import/reports", headers=lab).status_code == 403
    manual = client.post("/intake/manual", headers=lab, json={"source_reference": "one record by hand", "record": {
        "et_number": next_et_number(), "et_date": _day(30), "recipient_tag": f"M-{next_et_number()}",
        "farm_location": "Farm A", "embryo_stage": 7, "embryo_grade": 1}})
    assert manual.status_code == 201, manual.text  # one record entered by hand is not a bulk import
    users = {u["username"]: u for u in client.get("/admin/users", headers=auth_headers,
                                                   params={"search": "fr226_", "page_size": 100}).json()["items"]}
    made = client.put(f"/admin/users/{users['fr226_lab']['user_id']}", headers=auth_headers, json={"data_manager": True})
    assert made.status_code == 200 and made.json()["data_manager"] is True
    lab = headers(login(client, "fr226_lab"))
    assert client.get("/auth/me", headers=lab).json()["data_manager"] is True
    preview = client.post("/intake/preview", headers=lab, json=_small_import(next_et_number()))
    assert preview.status_code == 201, preview.text
    assert client.post(f"/intake/batches/{preview.json()['batch_id']}/commit", headers=lab).status_code == 200
    for name in ("fr226_res", "fr226_view"):  # neither writes records
        refused = client.put(f"/admin/users/{users[name]['user_id']}", headers=auth_headers, json={"data_manager": True})
        assert refused.status_code == 422, name
    assert client.put(f"/admin/users/{users['fr226_lab']['user_id']}", headers=auth_headers,
                      json={"data_manager": None}).status_code == 422
    moved = client.put(f"/admin/users/{users['fr226_lab']['user_id']}", headers=auth_headers, json={"role": "researcher"})
    assert moved.status_code == 200 and moved.json()["data_manager"] is False  # a researcher stops being one
    assert client.post("/intake/preview", headers=headers(login(client, "fr226_lab")),
                       json=_small_import(next_et_number())).status_code == 403
    assert client.put(f"/admin/users/{users['fr226_vet']['user_id']}", headers=auth_headers,
                      json={"data_manager": True}).status_code == 200
    vet = headers(login(client, "fr226_vet"))
    assert client.post("/intake/preview", headers=vet, json=_small_import(next_et_number())).status_code == 201


# ── FR2.33 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def _site(client, h, name, site_type="Farm"):
    made = client.post("/laboratories/", headers=h, json={"name": name, "site_type": site_type})
    assert made.status_code == 201, made.text
    return made.json()


def test_fr2_33_every_record_names_a_farm_of_the_register(client, auth_headers, db_session):
    from app.models.insemination import InseminationCycle
    from app.models.laboratory import Laboratory
    h = auth_headers
    n = next_et_number()
    farm = _site(client, h, f"Register Farm {n}")
    assert farm["is_farm"] is True  # a Farm always keeps animals
    cow = client.post("/recipients/", headers=h, json={"tag_id": f"FR233-{n}", "farm_location": f"  register farm {n} "})
    assert cow.status_code == 201 and cow.json()["farm_id"] == farm["laboratory_id"]
    assert cow.json()["farm_location"] == f"Register Farm {n}"  # the register's spelling
    t = client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": _day(40),
                                                    "recipient_id": cow.json()["recipient_id"],
                                                    "farm_id": farm["laboratory_id"]})
    assert t.status_code == 201, t.text
    assert t.json()["farm_location"] == f"Register Farm {n}" and t.json()["farm_id"] == farm["laboratory_id"]
    donor = client.post("/donors/", headers=h, json={"tag_id": f"D-{n}", "farm_location": f"REGISTER FARM {n}"})
    assert donor.status_code == 201 and donor.json()["farm_id"] == farm["laboratory_id"]
    session = client.post("/opu-sessions/", headers=h, json={"donor_id": donor.json()["donor_id"], "opu_date": _day(50),
                                                             "farm_location": f"Register Farm {n}"})
    assert session.status_code == 201 and session.json()["farm_id"] == farm["laboratory_id"]
    cycle = client.post("/inseminations/", headers=h, json={"recipient_id": cow.json()["recipient_id"],
                                                            "decision": "Not inseminated",
                                                            "decision_reason": "FR2.33 fixture"})
    assert cycle.status_code == 201, cycle.text
    kept = db_session.get(InseminationCycle, cycle.json()["cycle_id"])
    db_session.refresh(kept)
    assert kept.farm_id == farm["laboratory_id"]  # the recipient's farm
    blank = client.post("/recipients/", headers=h, json={"tag_id": f"FR233-B-{n}", "farm_location": "  "})
    assert blank.json()["farm_id"] is None and blank.json()["farm_location"] is None
    farms = db_session.query(Laboratory).filter(Laboratory.name.ilike(f"%register farm {n}%")).count()
    assert farms == 1  # never a second farm for another spelling


def test_fr2_33_a_farm_no_site_has_becomes_a_farm_of_its_own(client, auth_headers, db_session):
    from app.models.laboratory import Laboratory
    h = auth_headers
    n = next_et_number()
    first = client.post("/recipients/", headers=h, json={"tag_id": f"NEW-{n}", "farm_location": f"Unregistered {n}"})
    second = client.post("/recipients/", headers=h, json={"tag_id": f"NEW2-{n}", "farm_location": f"unregistered {n}"})
    assert first.json()["farm_id"] and first.json()["farm_id"] == second.json()["farm_id"]
    added = db_session.get(Laboratory, first.json()["farm_id"])
    assert (added.name, added.site_type, added.is_farm, added.client_id) == (f"Unregistered {n}", "Farm", True, None)
    site = client.get(f"/laboratories/{added.laboratory_id}", headers=h).json()
    assert site["is_farm"] is True and site["site_type"] == "Farm"  # listed as a farm; no client known (above)


def test_fr2_33_a_site_that_keeps_no_animals_is_not_a_farm_and_names_are_one_whatever_their_case(client, auth_headers,
                                                                                                    db_session):
    from .test_cross_organization_references import discard_refused_changes
    h = auth_headers
    n = next_et_number()
    lab = _site(client, h, f"Lab Only {n}", site_type="Laboratory")
    assert lab["is_farm"] is False
    refused = client.post("/recipients/", headers=h, json={"tag_id": f"LAB-{n}", "farm_id": lab["laboratory_id"]})
    assert refused.status_code == 422 and "keeps no" in refused.json()["detail"]
    discard_refused_changes(db_session)
    _site(client, h, f"Case Farm {n}")
    again = client.post("/laboratories/", headers=h, json={"name": f" CASE FARM {n} ", "site_type": "Farm"})
    assert again.status_code == 409  # a spelling cannot make a second site
    # A record that names the laboratory as a farm makes it one that keeps animals (DayZee Farms is both).
    named = client.post("/recipients/", headers=h, json={"tag_id": f"LAB2-{n}", "farm_location": f"lab only {n}"})
    assert named.status_code == 201 and named.json()["farm_id"] == lab["laboratory_id"]
    assert client.get(f"/laboratories/{lab['laboratory_id']}", headers=h).json()["is_farm"] is True


# ── FR2.48 and FR2.50: the import's other questions and its reported figures ───────────────────────────────────────

DATASETS = __import__("pathlib").Path(__file__).resolve().parents[3] / "OVULITE_DATASETS"


@pytest.fixture(scope="module")
def dataset_plan():
    if not DATASETS.is_dir():
        pytest.skip("OVULITE_DATASETS/ is not present")
    from app.services.dataset_import import build_plan
    return build_plan(DATASETS)


@pytest.fixture
def imported(db_session, dataset_plan):
    from app.models.organization import Organization
    from app.services.dataset_import import apply_plan
    org = Organization(name="Phase 4b import", slug=f"phase-4b-{next_et_number()}")
    db_session.add(org)
    db_session.flush()
    result = apply_plan(dataset_plan, db_session, org.organization_id)
    return db_session, org.organization_id, result


def test_fr2_48_every_import_question_is_a_review_flag_on_its_record(imported, dataset_plan):
    from app.models.recipient import Recipient
    from app.models.review_flag import ReviewFlag
    from app.models.sire import Sire
    from app.services.review_flags import sync_from_plan
    db, org_id, _ = imported
    flags = db.query(ReviewFlag).filter(ReviewFlag.organization_id == org_id).all()
    by_type = __import__("collections").Counter(f.record_type for f in flags)
    assert by_type["sire"] == 18 and by_type["client"] == 6 and by_type["donor"] == 2
    assert by_type["recipient"] == 62 and by_type["lab_sheet"] == 57 and by_type["treatment_cycle"] == 32
    assert by_type["reported_figure"] == 2 and by_type["transfer"] == 183 and "record" not in by_type
    # FR2.45: the three IVF batches that break a rule a new batch must meet, each a question on its batch.
    assert by_type["ivf_batch"] == 3
    # FR2.59 (Phase 7b): the 32 order lines that record a transfer or report pregnancies but name no transfer.
    assert by_type["order_line"] == 32
    assert len(flags) == 397 and all(f.status == "Open" for f in flags)  # none resolved by the import
    sire_flag = next(f for f in flags if f.record_type == "sire")
    sire = db.get(Sire, int(sire_flag.record_key))  # on the sire itself
    assert sire is not None and sire.organization_id == org_id
    cow_flag = next(f for f in flags if f.record_type == "recipient")
    assert db.get(Recipient, int(cow_flag.record_key)).organization_id == org_id
    assert sync_from_plan(db, org_id, dataset_plan.flags, {}) == 0  # once: a repeat import adds none


def test_fr2_48_a_records_questions_are_read_on_its_page(client, auth_headers, db_session, admin_org_id):
    from app.models.review_flag import ReviewFlag
    sire = client.post("/sires/", headers=auth_headers, json={"name": f"Flagged Bull {next_et_number()}"}).json()
    db_session.add(ReviewFlag(organization_id=admin_org_id, record_type="sire", record_key=str(sire["sire_id"]),
                              kind="possible_duplicate_sire", detail="SIR-X: may be SIR-Y", source="import",
                              source_key=f"import:possible_duplicate_sire|{next_et_number()}", status="Open"))
    db_session.commit()
    listed = client.get("/review-flags/", headers=auth_headers,
                        params={"record_type": "sire", "record_key": str(sire["sire_id"])}).json()
    assert listed["total"] == 1 and listed["items"][0]["record_key"] == str(sire["sire_id"])
    assert listed["items"][0]["kind_text"] == "This sire may be the same bull as another"


def test_fr2_50_reported_figures_are_kept_linked_and_never_counted(imported):
    from app.models.et_transfer import ETTransfer
    from app.models.reported_figure import ReportedFigure
    db, org_id, result = imported
    figures = db.query(ReportedFigure).filter(ReportedFigure.organization_id == org_id).all()
    lines = [f for f in figures if f.source == "client_report"]
    sheets = [f for f in figures if f.source == "summary_sheet"]
    assert (len(lines), len(sheets)) == (189, 139)
    assert sum(1 for f in lines if f.transfer_id) == 187  # two lines match no transfer, and are flagged
    assert all(f.client_id for f in lines)
    differs = [f for f in lines if f.matches_record is False]
    assert differs and all(f.differences for f in differs)
    assert db.query(ETTransfer).filter(ETTransfer.organization_id == org_id).count() == 931  # not one more
    assert result.counts["reported_figures"]["inserted"] == 328


def test_fr2_50_the_transfer_page_reads_what_the_client_was_told(client, auth_headers, db_session, admin_org_id):
    from app.models.reported_figure import ReportedFigure
    cow = client.post("/recipients/", headers=auth_headers, json={"tag_id": f"RF-{next_et_number()}"}).json()
    t = client.post("/transfers/", headers=auth_headers, json={"et_number": next_et_number(), "et_date": _day(60),
                                                               "recipient_id": cow["recipient_id"]}).json()
    before = client.get("/transfers/", headers=auth_headers, params={"page_size": 1}).json()["total"]
    db_session.add(ReportedFigure(organization_id=admin_org_id, source="client_report",
                                  source_key=f"RPT-{next_et_number()}", report="Monthly report",
                                  transfer_id=t["transfer_id"], label="Recipient", value_as_written="Pregnant",
                                  matches_record=False, differences="pc1: register no result, report Pregnant"))
    db_session.commit()
    shown = client.get("/reported-figures/", headers=auth_headers, params={"transfer_id": t["transfer_id"]}).json()
    assert len(shown) == 1 and shown[0]["value_as_written"] == "Pregnant" and shown[0]["matches_record"] is False
    assert client.get("/transfers/", headers=auth_headers, params={"page_size": 1}).json()["total"] == before
    assert client.get(f"/transfers/{t['transfer_id']}", headers=auth_headers).json()["pc1_result"] is None


# ── FR2.49 and REL-10 ──────────────────────────────────────────────────────────────────────────────────────────────

def test_fr2_49_a_stored_lab_record_that_breaks_a_rule_is_listed_needing_review(client, auth_headers, db_session,
                                                                                admin_org_id):
    from app.models.donor import Donor
    from app.models.ivf_batch import IVFBatch
    from app.models.opu_session import OPUSession
    donor = Donor(organization_id=admin_org_id, tag_id=f"OLD-{next_et_number()}")
    db_session.add(donor)
    db_session.flush()
    # 12 oocytes graded of 9 recovered, and 7 blastocysts of 4 cleaved: both refused for a new record.
    session = OPUSession(organization_id=admin_org_id, donor_id=donor.donor_id, opu_date=date.fromisoformat(_day(90)),
                         total_follicles=6, oocytes_recovered=9, grade_a_oocytes=6, grade_b_oocytes=6)
    db_session.add(session)
    db_session.flush()
    batch = IVFBatch(organization_id=admin_org_id, opu_id=session.opu_id, ivf_date=date.fromisoformat(_day(90)),
                     oocytes_used=9, cleaved_embryos=4, blastocysts=7)
    good = OPUSession(organization_id=admin_org_id, donor_id=donor.donor_id, opu_date=date.fromisoformat(_day(80)),
                      oocytes_recovered=9, grade_a_oocytes=3)
    db_session.add_all([batch, good])
    db_session.commit()
    sessions = {s["opu_id"]: s for s in client.get("/opu-sessions/", headers=auth_headers,
                                                   params={"donor_id": donor.donor_id, "page_size": 100}).json()["items"]}
    assert sessions[session.opu_id]["data_issues"], sessions[session.opu_id]  # listed, and says why
    assert sessions[good.opu_id]["data_issues"] == []  # a record that breaks nothing is not marked
    one = client.get(f"/ivf-batches/{batch.ivf_batch_id}", headers=auth_headers)
    assert one.status_code == 200 and any("blastocysts" in i for i in one.json()["data_issues"])
    listed = client.get("/ivf-batches/", headers=auth_headers, params={"opu_id": session.opu_id}).json()
    assert listed["total"] == 1 and listed["items"][0]["data_issues"]  # one such record never stops the list


# ── REL-4 ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_rel_4_an_event_the_rules_make_unique_is_refused_the_second_time(client, auth_headers):
    """Each rule that makes an event happen once, tried twice through the API. The second is refused (409 or 422)
    and nothing is saved twice. Others have tests of their own: a straw holds one embryo and a thaw happens once
    (test_embryo_bank.py), one open plan per embryo and recipient (test_field_rules.py), a file imported once unless
    confirmed (test_repeat_imports.py), a submission saved once (test_submission_keys.py), one account per address
    and one donor per tag and farm (test_phase_4a.py), one site per name (above)."""
    h = auth_headers
    refused = (409, 422)
    et = next_et_number()
    cow = client.post("/recipients/", headers=h, json={"tag_id": f"REL4-{et}"}).json()
    embryo = client.post("/embryos/", headers=h, json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Transferable"}).json()
    t = client.post("/transfers/", headers=h, json={"et_number": et, "et_date": _day(70), "recipient_id": cow["recipient_id"],
                                                    "embryo_id": embryo["embryo_id"]})
    assert t.status_code == 201, t.text
    t = t.json()
    other = client.post("/recipients/", headers=h, json={"tag_id": f"REL4-B-{et}"}).json()
    # The same ET number; the same embryo transferred again.
    assert client.post("/transfers/", headers=h, json={"et_number": et, "et_date": _day(70),
                                                       "recipient_id": other["recipient_id"]}).status_code in refused
    assert client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": _day(70),
                                                       "recipient_id": other["recipient_id"],
                                                       "embryo_id": embryo["embryo_id"]}).status_code in refused
    # A pregnancy check on the same day; a second calving record.
    path = f"/vet/transfers/{t['transfer_id']}"
    assert client.post(f"{path}/pregnancy-checks", headers=h, json={"check_date": _day(40), "result": "Pregnant"}).status_code == 201
    assert client.post(f"{path}/pregnancy-checks", headers=h,
                       json={"check_date": _day(40), "result": "Pregnant"}).status_code in refused
    assert client.post(f"{path}/calving", headers=h, json={"outcome": "Abortion", "recorded_as": "Abort"}).status_code == 201
    assert client.post(f"{path}/calving", headers=h, json={"outcome": "Abortion", "recorded_as": "Abort"}).status_code in refused
    # The same sire written in other capitals.
    name = f"Unique Bull {et}"
    assert client.post("/sires/", headers=h, json={"name": name}).status_code == 201
    assert client.post("/sires/", headers=h, json={"name": f"  {name.upper()} "}).status_code in refused
    # The same recipient tag at the same farm.
    farm = f"REL4 Farm {et}"
    assert client.post("/recipients/", headers=h, json={"tag_id": f"T-{et}", "farm_location": farm}).status_code == 201
    assert client.post("/recipients/", headers=h,
                       json={"tag_id": f"T-{et}", "farm_location": farm.lower()}).status_code in refused
    transfers = client.get("/transfers/", headers=h, params={"et_number": et}).json()
    assert transfers["total"] == 1  # nothing was saved twice


# ── SEC-5 ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_sec_5_everything_a_caller_sends_is_validated_before_it_changes_a_record():
    """Every body is a model that refuses unknown fields, or a file checked by its route (SEC-8); no route reads the raw
    body itself; every query and path value has a type the framework checks. With test_integrity_and_errors.py (each
    request model refuses unknown fields) and test_phase_4b's import and upload tests, nothing reaches a record
    unchecked."""
    import inspect as pyinspect

    from fastapi import UploadFile
    from pydantic import BaseModel

    from app.main import app

    from .test_role_access import _flat

    def params(dependant, kind):
        """Every parameter of `kind` on the operation and its dependencies (walked by hand: FastAPI's own helper is
        not in every version CI installs)."""
        found, stack = [], [dependant]
        while stack:
            node = stack.pop()
            stack.extend(node.dependencies)
            found += getattr(node, kind)
        return found

    raw, untyped, bodies = [], [], 0
    # This FastAPI wraps each included router: `_flat` opens them (the role-access test reads the routes the same way).
    for route in _flat(app.routes):
        body_params = params(route.dependant, "body_params")
        bodies += len(body_params)
        for param in body_params:
            annotation = param.field_info.annotation
            # An optional body (`Model | None`) or form field (`str | None`) is checked as what it holds.
            inner = [a for a in __import__("typing").get_args(annotation) if a is not type(None)]
            annotation = inner[0] if len(inner) == 1 else annotation
            ok = (isinstance(annotation, type) and issubclass(annotation, BaseModel)
                  and annotation.model_config.get("extra") == "forbid") or annotation in (UploadFile, str, int, bool)
            ok = ok or "UploadFile" in str(annotation)
            if not ok:
                raw.append(f"{route.path} {param.name}: {annotation}")
        for param in params(route.dependant, "query_params") + params(route.dependant, "path_params"):
            if param.field_info.annotation in (None, object) or "Any" == str(param.field_info.annotation):
                untyped.append(f"{route.path} {param.name}")
        source = pyinspect.getsource(route.endpoint)
        if "request.json(" in source or "request.body(" in source or "await request.form(" in source:
            raw.append(f"{route.path}: reads the raw request")
    assert bodies > 100  # the sweep reads the real routes (it once read none, and passed)
    assert raw == [], raw
    assert untyped == [], untyped


# ── FR2.46 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_fr2_46_a_corrected_outcome_reaches_model_monitoring_at_once(client, auth_headers, db_session, admin_org_id):
    from decimal import Decimal

    from app.models.prediction import Prediction
    h = auth_headers
    before = client.get("/predict/monitoring", headers=h).json()
    cow = client.post("/recipients/", headers=h, json={"tag_id": f"MON-{next_et_number()}"}).json()
    t = client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": _day(60),
                                                    "recipient_id": cow["recipient_id"]}).json()
    check = client.post(f"/vet/transfers/{t['transfer_id']}/pregnancy-checks", headers=h,
                        json={"check_date": _day(30), "result": "Open"}).json()
    used = Prediction(organization_id=admin_org_id, transfer_id=t["transfer_id"], model_name="test",
                      probability=Decimal("0.7"), selected_for_case=True, actual_outcome="Open")
    exploratory = Prediction(organization_id=admin_org_id, transfer_id=t["transfer_id"], model_name="test",
                             probability=Decimal("0.1"), actual_outcome="Open")
    db_session.add_all([used, exploratory])
    db_session.commit()
    now = client.get("/predict/monitoring", headers=h).json()
    assert now["resolved"] == before["resolved"] + 1  # the used prediction only, not the exploratory one
    assert now["pregnant"] == before["pregnant"]
    corrected = client.patch(f"/vet/pregnancy-checks/{check['check_id']}", headers=h, json={"result": "Pregnant"},
                             params={"reason": "the scan was read again"})
    assert corrected.status_code == 200, corrected.text
    after = client.get("/predict/monitoring", headers=h).json()
    assert after["resolved"] == now["resolved"] and after["pregnant"] == now["pregnant"] + 1  # in at once
    if now["resolved"] == 1:
        assert (now["brier_score"], after["brier_score"]) == (0.49, 0.09)  # (0.7 - 0)² then (0.7 - 1)²
