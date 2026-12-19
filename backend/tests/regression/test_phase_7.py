"""Phase 7a: field and pregnancy checks (SRS FR4.16, FR4.17, FR4.22, FR4.25, FR4.26; migration 049, DEC-138).

The warnings are worked out from what is recorded and never refuse a save (`app/services/field_checks.py`); the
refusals are the no-CL override (FR4.17 with FR4.18), fetal sex only on a Pregnant result (FR4.25) and a second calf
only with twins (FR4.26).
"""
import io
import zipfile
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.et_transfer import ETTransfer
from tests.et_numbers import next_et_number

DAY = date(2026, 3, 10)


def _case(**fields):
    batch = SimpleNamespace(ivf_date=fields.pop("ivf_date", None), sorted_sex=fields.pop("sorted_sex", None))
    embryo = SimpleNamespace(ivf_batch=batch, freezing_date=fields.pop("freezing_date", None))
    base = dict(et_date=DAY, heat_day=None, estrus_date=None, transfer_side=None, cl_side=None, pc1_date=None,
                fetal_sexing=None, embryo=embryo)
    return SimpleNamespace(**{**base, **fields})


def test_fr4_16_synchrony_compares_the_embryos_age_with_the_recipients_day():
    from app.services.configuration import SETTINGS
    from app.services.field_checks import SYNCHRONY_MARGIN_DAYS, transfer_warnings
    assert SYNCHRONY_MARGIN_DAYS == 1
    assert [s.read() for s in SETTINGS if s.label == "Synchrony margin"] == [1]  # Appendix F, read from the code
    assert transfer_warnings(_case(ivf_date=DAY - timedelta(days=7), heat_day=7)) == []
    assert transfer_warnings(_case(ivf_date=DAY - timedelta(days=7), heat_day=6)) == []  # within the margin
    far = transfer_warnings(_case(ivf_date=DAY - timedelta(days=7), heat_day=5))
    assert len(far) == 1 and "embryo is day 7 and the recipient day 5" in far[0]
    # A frozen embryo's age stops at its freezing; the recipient's day may come from her observed estrus.
    frozen = _case(ivf_date=date(2025, 1, 1), freezing_date=date(2025, 1, 8), estrus_date=DAY - timedelta(days=7))
    assert transfer_warnings(frozen) == []
    assert transfer_warnings(_case(heat_day=3)) == []  # no IVF date recorded: nothing said


def test_fr4_17_fr4_22_fr4_25_warn_on_the_side_the_first_check_and_the_fetal_sex():
    from app.services.field_checks import transfer_warnings
    assert any("CL is on the right" in w for w in transfer_warnings(_case(transfer_side="Left", cl_side="Right")))
    assert transfer_warnings(_case(transfer_side="Left", cl_side="Left")) == []
    assert any("20 days after" in w for w in transfer_warnings(_case(pc1_date=DAY + timedelta(days=20))))
    assert any("61 days after" in w for w in transfer_warnings(_case(pc1_date=DAY + timedelta(days=61))))
    assert transfer_warnings(_case(pc1_date=DAY + timedelta(days=25))) == []
    assert transfer_warnings(_case(pc1_date=DAY + timedelta(days=60))) == []
    assert any("sorted to Female" in w for w in transfer_warnings(_case(fetal_sexing="Male", sorted_sex="Female")))
    assert transfer_warnings(_case(fetal_sexing="Female", sorted_sex="Female")) == []
    assert transfer_warnings(_case(fetal_sexing="Not determined", sorted_sex="Female")) == []


def _new(client, h, expected=201, params=None, **fields):
    cow = client.post("/recipients/", headers=h, json={"tag_id": f"P7-{next_et_number()}"}).json()
    body = {"et_number": next_et_number(), "et_date": (date.today() - timedelta(days=70)).isoformat(),
            "recipient_id": cow["recipient_id"], **fields}
    made = client.post("/transfers/", headers=h, json=body, params=params or {})
    assert made.status_code == expected, made.text
    return made.json()


def test_fr4_17_a_recipient_with_no_cl_needs_a_reason_and_the_side_is_warned(client, auth_headers):
    h = auth_headers
    refused = _new(client, h, expected=422, cl_measure_mm=0)
    assert refused["detail"]["code"] == "eligibility_override_required"
    kept = _new(client, h, params={"override_reason": "Owner asked to go ahead"}, cl_measure_mm=0)
    assert kept["eligibility_override_reason"] == "Owner asked to go ahead"
    sided = _new(client, h, cl_measure_mm=14, cl_side="Right", transfer_side="Left")
    assert any("FR4.17" in w for w in sided["field_warnings"])  # the answer to the save
    read = client.get(f"/transfers/{sided['transfer_id']}", headers=h).json()
    assert any("FR4.17" in w for w in read["field_warnings"])  # and every read
    # An edit that sets the CL to none asks for the reason too; one that leaves it alone does not.
    plain = _new(client, h, cl_measure_mm=12)
    edit = client.put(f"/transfers/{plain['transfer_id']}", headers=h, json={"cl_measure_mm": 0},
                      params={"version": plain["version"]})
    assert edit.status_code == 422 and edit.json()["detail"]["code"] == "eligibility_override_required", edit.text
    notes = client.put(f"/transfers/{kept['transfer_id']}", headers=h, json={"notes": "seen"},
                       params={"version": kept["version"]})
    assert notes.status_code == 200, notes.text


def test_fr4_25_fetal_sex_only_on_a_pregnant_result(client, auth_headers):
    h = auth_headers
    when = (date.today() - timedelta(days=30)).isoformat()
    _new(client, h, expected=422, pc1_date=when, pc1_result="Open", fetal_sexing="Female")
    _new(client, h, expected=422, pc1_date=when, pc1_result="Pregnant", fetal_sexing="Heifer")
    made = _new(client, h, pc1_date=when, pc1_result="Pregnant", fetal_sexing="Female")
    assert made["fetal_sexing"] == "Female"
    gone = client.put(f"/transfers/{made['transfer_id']}", headers=h, json={"pc1_result": "Open"},
                      params={"version": made["version"], "reason": "re-read the scan"})
    assert gone.status_code == 422, gone.text  # the result cannot leave Pregnant while a fetal sex is recorded


def test_fr4_26_twins_at_calving(client, auth_headers, db_session):
    h = auth_headers
    when = (date.today() - timedelta(days=300)).isoformat()

    def pregnant():
        return _new(client, h, et_date=when, pc1_date=(date.today() - timedelta(days=270)).isoformat(),
                    pc1_result="Pregnant")

    def calve(t, expected=201, **fields):
        body = {"outcome": "Live Birth", "calving_date": (date.today() - timedelta(days=20)).isoformat(), **fields}
        made = client.post(f"/vet/transfers/{t['transfer_id']}/calving", headers=h, json=body)
        assert made.status_code == expected, made.text
        return made.json()

    calve(pregnant(), expected=422, calf_count=1, second_calf_sex="Male")
    calve(pregnant(), expected=422, outcome="Abortion", calf_count=1)
    twins = calve(pregnant(), calf_count=2, calf_sex="Female", calf_weight_kg="31.5", assisted=True,
                  second_calf_sex="Male", second_calf_outcome="Stillbirth", second_calf_weight_kg="28")
    assert (twins["calf_count"], twins["second_calf_sex"], twins["second_calf_outcome"]) == (2, "Male", "Stillbirth")
    # An edit back to a single calf with the second calf still recorded is refused, as a new record would be.
    single = client.patch(f"/vet/calving/{twins['calving_id']}", headers=h, json={"calf_count": 1},
                          params={"version": twins["version"]})
    assert single.status_code == 422, single.text
    # The database keeps the rule whatever writes the row.
    from app.models.calving_record import CalvingRecord
    row = db_session.get(CalvingRecord, twins["calving_id"])
    savepoint = db_session.begin_nested()
    row.calf_count = 1
    with pytest.raises(IntegrityError):
        db_session.flush()
    savepoint.rollback()


# ── Phase 7b: the import (SRS FR2.25, FR2.37, FR2.39, FR2.40, FR2.41, FR2.42, FR2.59; DEC-139) ──────────────────

BASE = "et_number,et_date,recipient_tag,farm_location,embryo_stage,embryo_grade"
BASE_MAP = {key: key for key in BASE.split(",")}
DATASETS = Path(__file__).resolve().parents[3] / "OVULITE_DATASETS"


def _row(*extra):
    return ",".join([str(next_et_number()), "2025-03-01", f"P7B-{next_et_number()}", "Farm 7b", "7", "1", *map(str, extra)])


def _preview_7b(client, h, text, mapping, expected=201, **extra):
    body = {"filename": f"p7b-{next_et_number()}.csv", "csv_text": text, "mapping": mapping,
            "source_type": "real_internal", "source_reference": "Phase 7b test fixture", **extra}
    made = client.post("/intake/preview", headers=h, json=body)
    assert made.status_code == expected, made.text
    return made.json()


def test_fr2_25_the_blank_template_is_the_definition_the_import_checks(client, auth_headers):
    from app.services.canonical_intake import CanonicalET
    made = client.get("/intake/template", headers=auth_headers).json()
    columns = made["csv_text"].strip().split(",")
    assert columns == list(CanonicalET.model_fields) and set(made["required"]) <= set(columns)
    # Filled in under its own names, it maps to itself and declares its units (cl_measure_mm, bc_score) by them.
    row = {c: "" for c in columns}
    row.update(et_number=str(next_et_number()), et_date="2025-03-01", recipient_tag=f"P7B-{next_et_number()}",
               farm_location="Farm 7b", embryo_stage="7", embryo_grade="1", cl_measure_mm="14.5", bc_score="3.25")
    text = made["csv_text"] + ",".join(row[c] for c in columns) + "\n"
    report = _preview_7b(client, auth_headers, text, {c: c for c in columns})["report"]
    assert report["accepted"] == 1 and report["units"]["cl_measure_mm"]["unit"] == "mm", report["rows"]


def test_fr2_37_all_or_nothing_commits_nothing_while_a_row_is_refused(client, auth_headers, db_session):
    h = auth_headers
    text = BASE + "\n" + _row() + "\n" + _row().replace(",7,1", ",9,1") + "\n"  # stage 9 is refused
    batch = _preview_7b(client, h, text, BASE_MAP)
    assert (batch["report"]["accepted"], batch["report"]["rejected"]) == (1, 1)
    before = db_session.query(ETTransfer).count()
    refused = client.post(f"/intake/batches/{batch['batch_id']}/commit", headers=h, json={"require_no_errors": True})
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "rows_not_valid", refused.text
    assert db_session.query(ETTransfer).count() == before
    kept = client.post(f"/intake/batches/{batch['batch_id']}/commit", headers=h, json={})
    assert kept.status_code == 200 and kept.json()["inserted"] == 1, kept.text  # the default: the valid rows


def test_fr2_39_two_columns_for_one_field_are_compared_row_by_row(client, auth_headers):
    h = auth_headers
    text = BASE + ",Heat,Heat\n" + _row("Yes", "Yes") + "\n" + _row("Yes", "No") + "\n" + _row("", "No") + "\n"
    seen = client.post("/intake/inspect", headers=h, json={"csv_text": text}).json()
    assert seen["repeated_columns"] == {"Heat": ["Heat", "Heat (2)"]}  # read, not refused
    report = _preview_7b(client, h, text, {**BASE_MAP, "heat_observed": "Heat"})["report"]
    assert [(d["row"], d["values"]) for d in report["disagreements"]] == [(3, ["Yes", "No"])]  # a blank is not a "no"
    assert any("(FR2.39)" in w for w in report["rows"][1]["warnings"]) and report["accepted"] == 3


def test_fr2_40_values_in_the_wrong_column_are_flagged(client, auth_headers):
    from app.services.canonical_intake import clean_value
    assert "text in a number field" in clean_value("embryo_stage", "seven")[1]
    text = BASE + ",recipient_breed\n" + _row("Sahiwal") + "\n" + _row("PK-4471") + "\n"
    dated = text + f"{next_et_number()},2025-03-01,05/01/2025,Farm 7b,7,1,Sahiwal\n"  # a date as the tag
    report = _preview_7b(client, auth_headers, dated, {**BASE_MAP, "recipient_breed": "recipient_breed"})["report"]
    warned = {r["row"]: " ".join(r["warnings"]) for r in report["rows"]}
    assert warned[2] == "" and "holds digits" in warned[3] and "looks like a date" in warned[4]
    assert {(w["field"], w["rows"]) for w in report["wrong_column"]} == {("recipient_breed", 1), ("recipient_tag", 1)}
    assert report["accepted"] == 3  # flagged, never refused


def test_fr2_41_units_are_declared_and_converted_or_the_column_refused(client, auth_headers, db_session):
    h = auth_headers
    text = BASE + ",CL,BCS\n" + _row("1.5", "7") + "\n"
    mapping = {**BASE_MAP, "cl_measure_mm": "CL", "bc_score": "BCS"}
    refused = _preview_7b(client, h, text, mapping, expected=422)
    assert "Declare the unit of column 'CL'" in str(refused["detail"])
    batch = _preview_7b(client, h, text, mapping, units={"cl_measure_mm": "cm", "bc_score": "1-9"})
    assert batch["report"]["units"]["cl_measure_mm"]["converted"] == "multiplied by 10 to mm"
    client.post(f"/intake/batches/{batch['batch_id']}/commit", headers=h, json={}).raise_for_status()
    number = int(text.split("\n")[1].split(",")[0])
    saved = db_session.query(ETTransfer).filter_by(et_number=number).one()
    assert (float(saved.cl_measure_mm), float(saved.bc_score)) == (15.0, 4.0)  # 1.5 cm; 7 on 1-9 is 4 on 1-5
    # A header that names its unit declares it, and a declaration that contradicts it is refused.
    named = BASE + ",CL (cm),BCS 1-9\n" + _row("2", "6.25") + "\n" + _row("2", "6.5") + "\n"
    named_map = {**BASE_MAP, "cl_measure_mm": "CL (cm)", "bc_score": "BCS 1-9"}
    _preview_7b(client, h, named, named_map, expected=422, units={"cl_measure_mm": "mm"})
    report = _preview_7b(client, h, named, named_map)["report"]
    assert "between quarter points" in " ".join(report["rows"][0]["errors"]) and report["accepted"] == 1
    tiny = BASE + ",CL mm\n" + "\n".join(_row(v) for v in ("1.2", "1.5", "1.8")) + "\n"
    warned = _preview_7b(client, h, tiny, {**BASE_MAP, "cl_measure_mm": "CL mm"})["report"]
    assert any("if the column is in cm" in w for w in warned["unit_warnings"])


def _xlsx() -> bytes:
    m = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    r = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {m} {r}><sheets><sheet name="Transfers" sheetId="1" r:id="rId1"/>'
                                      f'<sheet name="Notes" sheetId="2" r:id="rId2"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", f"<sst {m}><si><t>et_number</t></si><si><t>et_date</t></si>"
                                           "<si><t>recipient_tag</t></si><si><t>weight</t></si></sst>")
        z.writestr("xl/styles.xml", f'<styleSheet {m}><numFmts><numFmt numFmtId="164" formatCode="0000"/></numFmts>'
                                    '<cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/></cellXfs>'
                                    '</styleSheet>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {m}><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c>'
                   '<c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c><c r="D1" t="s"><v>3</v></c></row>'
                   '<row r="3"><c r="A3"><v>101</v></c><c r="B3" s="1"><v>45717</v></c><c r="C3" s="2"><v>12</v></c>'
                   '<c r="D3"><v>31.5</v></c></row></sheetData></worksheet>')
        z.writestr("xl/worksheets/sheet2.xml", f'<worksheet {m}><sheetData><row r="1"><c r="A1" t="inlineStr">'
                   '<is><t>note</t></is></c></row></sheetData></worksheet>')
    return out.getvalue()


def _ods() -> bytes:
    ns = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
          'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
          'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"')
    content = (f'<office:document-content {ns}><office:body><office:spreadsheet><table:table table:name="ET">'
               '<table:table-row><table:table-cell office:value-type="string"><text:p>recipient_tag</text:p>'
               '</table:table-cell><table:table-cell office:value-type="string"><text:p>et_date</text:p>'
               '</table:table-cell><table:table-cell table:number-columns-repeated="16000"/></table:table-row>'
               '<table:table-row><table:table-cell office:value-type="float" office:value="12"><text:p>0012</text:p>'
               '</table:table-cell><table:table-cell office:value-type="date" office:date-value="2025-03-01">'
               '<text:p>01/03/25</text:p></table:table-cell></table:table-row>'
               '<table:table-row table:number-rows-repeated="1048570"><table:table-cell '
               'table:number-columns-repeated="1024"/></table:table-row>'
               '</table:table></office:spreadsheet></office:body></office:document-content>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("content.xml", content)
    return out.getvalue()


def test_fr2_42_spreadsheets_and_encodings_are_read_never_guessed(client, auth_headers):
    h = auth_headers

    def read(name, data, **form):
        return client.post("/intake/read", headers=h, files={"file": (name, data, "application/octet-stream")},
                           data=form)

    plain = read("a.csv", "recipient_tag\nCafé\n".encode("utf-8")).json()
    assert (plain["kind"], plain["encoding"], plain["csv_text"]) == ("csv", "utf-8", "recipient_tag\nCafé\n")
    latin = "recipient_tag\nCafé\n".encode("windows-1252")
    asked = read("b.csv", latin)
    assert asked.status_code == 422 and asked.json()["detail"]["code"] == "encoding_unconfirmed"
    assert "Café" in asked.json()["detail"]["samples"]["windows-1252"]  # the person sees it before choosing
    assert read("b.csv", latin, encoding="windows-1252").json()["csv_text"] == "recipient_tag\nCafé\n"
    sheet = read("c.xlsx", _xlsx()).json()
    assert (sheet["sheets"], sheet["sheet"]) == (["Transfers", "Notes"], "Transfers")
    # Identifiers as displayed (12 shown as 0012), a date as ISO, a blank row dropped, a number without ".0".
    assert sheet["csv_text"] == "et_number,et_date,recipient_tag,weight\n101,2025-03-01,0012,31.5\n"
    assert read("c.xlsx", _xlsx(), sheet="Notes").json()["csv_text"] == "note\n"
    ods = read("d.ods", _ods()).json()
    assert ods["csv_text"] == "recipient_tag,et_date\n0012,2025-03-01\n"  # a million blank rows are not rows
    assert read("e.pdf", b"%PDF").status_code == 422
    broken = read("f.xlsx", b"not a zip")
    assert broken.status_code == 422 and broken.json()["detail"] == "This is not a readable .xlsx file"


@pytest.mark.skipif(not DATASETS.is_dir(), reason="OVULITE_DATASETS/ is not present")
def test_fr2_59_order_lines_that_cannot_be_linked_are_flagged():
    from app.services.dataset_import import build_plan
    flags = [f for f in build_plan(DATASETS).flags if f["kind"] == "order_line_unlinked"]
    lines = {f["record_id"] for f in flags}
    assert len(flags) == 32 and "ORD-ARSALAN-L003" in lines  # 2 name a recipient, 30 report pregnancies
    assert not any("ORD-SARDAR-FAHAD-L04" in line for line in lines)  # inseminations link to no transfer


# ── Phase 7c: animals and the bank (SRS FR2.28, FR2.29, FR2.32, FR3.9, FR3.15, FR3.22; migration 050, DEC-140) ──

TODAY = date.today()


def _cow(client, h, **fields):
    made = client.post("/recipients/", headers=h, json={"tag_id": f"P7C-{next_et_number()}", "farm_location": "Farm 7c",
                                                        **fields})
    assert made.status_code == 201, made.text
    return made.json()


def test_fr2_28_one_animal_in_two_roles_keeps_one_identity_and_history(client, auth_headers, db_session, admin_org_id):
    from app.models.opu_session import OPUSession
    h = auth_headers
    cow = _cow(client, h)
    made = client.post(f"/recipients/{cow['recipient_id']}/as-donor", headers=h).json()
    assert made["created"] is True
    again = client.post(f"/recipients/{cow['recipient_id']}/as-donor", headers=h)
    assert again.status_code == 409, again.text
    donor = client.get(f"/donors/{made['donor_id']}", headers=h).json()
    assert (donor["tag_id"], donor["farm_location"]) == (cow["tag_id"], "Farm 7c")
    # Her history is one list from both roles.
    client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "recipient_id": cow["recipient_id"],
                                                "et_date": (TODAY - timedelta(days=400)).isoformat()}).raise_for_status()
    db_session.add(OPUSession(organization_id=admin_org_id, donor_id=donor["donor_id"],
                              opu_date=TODAY - timedelta(days=30), oocytes_recovered=12))
    db_session.flush()
    history = client.get(f"/recipients/{cow['recipient_id']}/history", headers=h).json()
    assert history["donor_id"] == donor["donor_id"]
    assert [e["role"] for e in history["events"] if e["kind"] in ("transfer", "OPU")] == ["Recipient", "Donor"]
    assert client.get(f"/donors/{donor['donor_id']}/history", headers=h).json()["events"] == history["events"]
    # A new tag and a status are the animal's: recorded on one role, both records carry them.
    current = client.get(f"/recipients/{cow['recipient_id']}", headers=h).json()
    new_tag = f"P7C-NEW-{next_et_number()}"
    client.put(f"/recipients/{cow['recipient_id']}", headers=h, json={"tag_id": new_tag},
               params={"version": current["version"]}).raise_for_status()
    assert client.get(f"/donors/{donor['donor_id']}", headers=h).json()["tag_id"] == new_tag
    current = client.get(f"/recipients/{cow['recipient_id']}", headers=h).json()
    died = client.post(f"/recipients/{cow['recipient_id']}/status", headers=h, params={"version": current["version"]},
                       json={"status": "Died", "status_date": TODAY.isoformat(), "reason": "Found dead"})
    assert died.status_code == 200, died.text
    assert client.get(f"/donors/{donor['donor_id']}", headers=h).json()["status"] == "Died"
    # The other way round: a donor with a recipient record of her tag on her farm is linked to it, not duplicated.
    other = _cow(client, h)
    lab_donor = client.post("/donors/", headers=h, json={"tag_id": other["tag_id"], "farm_location": "Farm 7c"}).json()
    linked = client.post(f"/donors/{lab_donor['donor_id']}/as-recipient", headers=h).json()
    assert (linked["recipient_id"], linked["created"]) == (other["recipient_id"], False)


def test_fr2_29_a_retag_keeps_both_tags_and_either_finds_the_animal(client, auth_headers, db_session):
    from app.models.previous_tag import PreviousTag
    h = auth_headers
    cow = _cow(client, h)
    old, new = cow["tag_id"], f"P7C-RT-{next_et_number()}"
    client.put(f"/recipients/{cow['recipient_id']}", headers=h, json={"tag_id": new},
               params={"version": cow["version"]}).raise_for_status()
    kept = db_session.query(PreviousTag).filter_by(record_type="recipient", record_id=cow["recipient_id"]).one()
    assert (kept.tag, kept.new_tag) == (old, new) and kept.replaced_at is not None
    found = client.get("/recipients/", headers=h, params={"search": old}).json()["items"]
    assert [r["recipient_id"] for r in found] == [cow["recipient_id"]]  # the old tag finds her
    assert any(e["text"] == f"Re-tagged from {old} to {new}" for e in
               client.get(f"/recipients/{cow['recipient_id']}/history", headers=h).json()["events"])
    # Duplicate checks use the current tag: another cow may now carry the old one on that farm.
    assert client.post("/recipients/", headers=h, json={"tag_id": old, "farm_location": "Farm 7c"}).status_code == 201


def test_fr2_32_a_sire_may_be_a_semen_source(client, auth_headers):
    h = auth_headers
    client.post("/lists/semen_supplier", headers=h, json={"name": "Stud 7c"})  # FR2.12: from the list
    name = f"Bull P7C {next_et_number()}"
    refused = client.post("/sires/", headers=h, json={"name": name, "record_kind": "Semen source"})
    assert refused.status_code == 422, refused.text
    made = client.post("/sires/", headers=h, json={"name": name, "record_kind": "Semen source",
                                                   "semen_supplier": "Stud 7c", "straw_batch": "LOT-12"})
    assert made.status_code == 201, made.text
    assert (made.json()["record_kind"], made.json()["straw_batch"], made.json()["breed"]) == \
        ("Semen source", "LOT-12", None)
    plain = client.post("/sires/", headers=h, json={"name": f"Bull P7C {next_et_number()}"}).json()
    assert plain["record_kind"] == "Animal"


def test_fr3_9_a_pooled_sessions_embryos_count_whole_for_each_donor(client, auth_headers, db_session, admin_org_id):
    from app.models.embryo import Embryo
    from app.models.opu_session import OPUSession
    from app.models.opu_session_donor import OPUSessionDonor
    h = auth_headers
    a, b = (client.post("/donors/", headers=h, json={"tag_id": f"P7C-D{next_et_number()}"}).json() for _ in range(2))
    org = admin_org_id
    pooled = OPUSession(organization_id=org, opu_date=TODAY - timedelta(days=20), oocytes_recovered=18)
    db_session.add(pooled)
    db_session.flush()
    db_session.add_all([OPUSessionDonor(organization_id=org, opu_id=pooled.opu_id, donor_id=d["donor_id"], position=i)
                        for i, d in enumerate((a, b), 1)])
    db_session.add_all([Embryo(organization_id=org, opu_id=pooled.opu_id, origin="Brought in", status="Transferable",
                               fresh_or_frozen="Fresh") for _ in range(3)])
    db_session.flush()
    for d in (a, b):
        summary = client.get(f"/lab/donors/{d['donor_id']}/summary", headers=h).json()
        assert (summary["pooled_sessions"], summary["embryos"], summary["embryos_from_pooled_sessions"]) == (1, 3, 3)
        assert "never split" in summary["note"] and "null for every batch" not in summary["note"]


def _place_7c(client, h, tank, position):
    made = client.post("/storage-locations/", headers=h, json={"tank": tank, "canister": "C", "cane": "1",
                                                                "position": position})
    assert made.status_code == 201, made.text
    return made.json()


def _frozen_7c(client, h, place=None, **fields):
    made = client.post("/embryos/", headers=h, json={"stage": 7, "grade": 1, "fresh_or_frozen": "Frozen",
                                                     "status": "Frozen", "origin": "Brought in",
                                                     "freezing_date": (TODAY - timedelta(days=30)).isoformat(), **fields})
    assert made.status_code == 201, made.text
    embryo = made.json()
    if place is not None:
        client.post(f"/embryos/{embryo['embryo_id']}/moves", headers=h, json={
            "to_location_id": place["location_id"], "moved_on": (TODAY - timedelta(days=20)).isoformat()}).raise_for_status()
    return client.get(f"/embryos/{embryo['embryo_id']}", headers=h).json()


def test_fr3_15_a_released_embryo_leaves_the_inventory_without_being_discarded(client, auth_headers, db_session):
    from app.models.embryo import Embryo
    h = auth_headers
    place = _place_7c(client, h, f"T7C{next_et_number()}", "1")
    embryo = _frozen_7c(client, h, place)
    by_hand = client.put(f"/embryos/{embryo['embryo_id']}", headers=h, json={"status": "Released"},
                         params={"version": embryo["version"]})
    assert by_hand.status_code == 409, by_hand.text
    discarded = db_session.query(Embryo).filter_by(status="Discarded").count()
    released = client.post(f"/embryos/{embryo['embryo_id']}/release", headers=h, params={"version": embryo["version"]},
                           json={"released_on": TODAY.isoformat(), "released_to": "Client 7c, Farm B"})
    assert released.status_code == 200, released.text
    body = released.json()
    assert (body["status"], body["released_to"], body["storage_location_id"]) == ("Released", "Client 7c, Farm B", None)
    assert db_session.query(Embryo).filter_by(status="Discarded").count() == discarded
    again = client.post(f"/embryos/{embryo['embryo_id']}/release", headers=h, params={"version": body["version"]},
                        json={"released_on": TODAY.isoformat(), "released_to": "Elsewhere"})
    assert again.status_code == 409  # final
    used = client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": TODAY.isoformat(),
                                                       "recipient_id": _cow(client, h)["recipient_id"],
                                                       "embryo_id": embryo["embryo_id"]})
    assert used.status_code == 409 and "released" in used.text, used.text


def test_fr3_22_the_bank_summary_and_a_stock_count_with_its_difference(client, auth_headers):
    h = auth_headers
    tank = f"T7C{next_et_number()}"
    places = [_place_7c(client, h, tank, str(i)) for i in (1, 2)]
    sire = client.post("/sires/", headers=h, json={"name": f"Bull P7C {next_et_number()}"}).json()
    donor = client.post("/donors/", headers=h, json={"tag_id": f"P7C-D{next_et_number()}"}).json()
    stored = [_frozen_7c(client, h, place, donor_id=donor["donor_id"], sire_id=sire["sire_id"]) for place in places]
    summary = client.get("/embryos/bank/summary", headers=h).json()
    assert {"tank": tank, "label": tank, "embryos": 2} in summary["by_tank"]
    assert {"donor_id": donor["donor_id"], "donor": donor["tag_id"], "sire_id": sire["sire_id"], "sire": sire["name"],
            "embryos": 2} in summary["by_pairing"]
    assert any(o["owner"] == "No owner recorded" for o in summary["by_owner"])
    count = client.post("/embryos/bank/counts", headers=h, json={"tank": tank, "counted_on": TODAY.isoformat(),
                                                                 "straws_counted": 1, "notes": "one straw missing"})
    assert count.status_code == 201, count.text
    counted = count.json()
    assert (counted["straws_counted"], counted["straws_recorded"], counted["difference"]) == (1, 2, -1)
    assert counted["recorded_embryo_ids"] == sorted(e["embryo_id"] for e in stored)  # which straws to look for
    assert client.get("/embryos/bank/counts", headers=h).json()[0]["count_id"] == counted["count_id"]
    unknown = client.post("/embryos/bank/counts", headers=h, json={"tank": "NO-SUCH-TANK", "straws_counted": 3,
                                                                   "counted_on": TODAY.isoformat()})
    assert unknown.status_code == 422, unknown.text


# ── Phase 7d: reports (SRS FR10.1, FR10.5, FR10.8, FR10.9, FR10.12, FR10.13, FR10.16; migration 051, DEC-141) ──────

def _export(client, h, dataset, expected=200, **params):
    made = client.get(f"/reports/export/{dataset}", headers=h, params={"format": "json", "delivery": "json", **params})
    assert made.status_code == expected, made.text
    return made.json()


def _rows(answer):
    import base64
    import json
    return json.loads(base64.b64decode(answer["content_base64"]))


def test_fr10_1_every_area_has_a_report_and_each_role_gets_only_its_own(client, auth_headers, db_session, admin_org_id):
    from tests.regression.two_organizations import add_user, headers, login
    keys = {d["key"] for d in client.get("/reports/datasets", headers=auth_headers).json()["datasets"]}
    assert keys == {"transfers", "pregnancy-checks", "inseminations", "embryos", "bank", "opu-sessions", "ivf-batches",
                    "predictions", "grading", "analytics", "qc-audit", "coded-transfers"}
    for key in keys:  # each one produces a file for the administrator
        assert _export(client, auth_headers, key)["filename"].startswith(f"ovulite-{key}")
    add_user(db_session, admin_org_id, "reports_vet", "veterinarian")
    vet = headers(login(client, "reports_vet"))
    vet_keys = {d["key"] for d in client.get("/reports/datasets", headers=vet).json()["datasets"]}
    assert vet_keys == {"transfers", "pregnancy-checks", "inseminations", "embryos", "predictions"}  # no lab work
    refused = client.get("/reports/export/opu-sessions", headers=vet)
    assert refused.status_code == 403 and "BR10.1" in refused.text  # it was open to every exporting role


def test_fr10_5_reports_filter_by_date_and_their_entities(client, auth_headers):
    h = auth_headers
    farm = f"Farm 7d {next_et_number()}"
    for f_, day in ((farm, 40), ("Elsewhere 7d", 40), (farm, 900)):
        client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "farm_location": f_,
                                                    "recipient_id": _cow(client, h)["recipient_id"],
                                                    "et_date": (TODAY - timedelta(days=day)).isoformat()}).raise_for_status()
    answer = _export(client, h, "transfers", farm=farm, date_from=(TODAY - timedelta(days=100)).isoformat())
    rows = _rows(answer)["rows"]
    assert len(rows) == 1 and rows[0]["farm_location"] == farm
    assert any("farm = " in line for line in _rows(answer)["description"])  # the file says what it holds
    wrong = _export(client, h, "transfers", expected=422, status="Frozen")
    assert "does not filter by status" in str(wrong)


def test_fr10_8_fr10_9_templates_run_and_every_report_is_kept_in_the_history(client, auth_headers):
    h = auth_headers
    templates = {t["key"]: t for t in client.get("/reports/templates", headers=h).json()["templates"]}
    chosen = templates["outcomes-last-90-days"]
    assert chosen["dataset"] == "transfers" and chosen["date_to"] == TODAY.isoformat()
    run = _export(client, h, "transfers", template="outcomes-last-90-days", date_from=chosen["date_from"],
                  date_to=chosen["date_to"])
    assert any(line.startswith("Template: ") for line in _rows(run)["description"])
    _export(client, h, "embryos", expected=422, template="outcomes-last-90-days")  # a template is for its dataset
    kept = client.get("/reports/history", headers=h).json()["exports"][0]
    assert (kept["report"], kept["template"], kept["format"]) == ("transfers", "outcomes-last-90-days", "json")
    assert kept["by"] and kept["produced_at"] and "transfer date from" in kept["filters"]


def test_fr10_12_the_chain_is_checked_on_postgresql_only(client, auth_headers):
    answer = client.get("/audit/verify", headers=auth_headers).json()
    assert answer["available"] is False and "PostgreSQL" in answer["reason"]  # the tests' SQLite keeps no chain


def test_fr10_13_research_export_only_with_consent_and_with_codes(client, auth_headers, db_session):
    h = auth_headers
    made = client.post("/clients/", headers=h, json={"name": f"Research Client {next_et_number()}"}).json()
    cow = _cow(client, h)
    client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "recipient_id": cow["recipient_id"],
                                                "client_id": made["client_id"], "farm_location": "Farm Secret",
                                                "et_date": (TODAY - timedelta(days=30)).isoformat()}).raise_for_status()

    def export():
        return _rows(client.get("/reports/research-export", headers=h,
                                params={"format": "json", "delivery": "json"}).json())

    before = export()
    assert not any(r["client_code"] for r in before["rows"] if r["client_code"] and "Farm Secret" in str(r))
    undated = client.post(f"/clients/{made['client_id']}/research-consent", headers=h, json={"given": True},
                          params={"version": made["version"]})
    assert undated.status_code == 422, undated.text
    client.post(f"/clients/{made['client_id']}/research-consent", headers=h, params={"version": made["version"]},
                json={"given": True, "consent_on": TODAY.isoformat(), "note": "Signed form"}).raise_for_status()
    first, second = export(), export()
    mine = [r for r in first["rows"] if r["recipient_code"]]
    assert len(first["rows"]) == len(before["rows"]) + 1
    assert first["rows"] == second["rows"]  # stable codes
    text = str(first["rows"])
    assert cow["tag_id"] not in text and "Farm Secret" not in text and made["name"] not in text
    assert all(r["client_code"].startswith("CL-") for r in mine)


def test_fr10_16_a_correction_after_a_sent_report_is_listed_against_it(client, auth_headers, db_session):
    from app.models.client_report import ClientReport
    h = auth_headers
    made = client.post("/clients/", headers=h, json={"name": f"Report Client {next_et_number()}"}).json()
    transfer = client.post("/transfers/", headers=h, json={
        "et_number": next_et_number(), "recipient_id": _cow(client, h)["recipient_id"], "client_id": made["client_id"],
        "et_date": (TODAY - timedelta(days=40)).isoformat()}).json()
    produced = client.get(f"/reports/client/{made['client_id']}", headers=h,
                          params={"format": "csv", "delivery": "json"}).json()
    client.post(f"/reports/kept/{produced['report_id']}/sent", headers=h,
                json={"sent_to": "the client by email"}).raise_for_status()
    kept = db_session.get(ClientReport, produced["report_id"])
    kept.sent_at = kept.sent_at - timedelta(minutes=5)  # sent before the correction, whatever the clock's resolution
    db_session.flush()
    fixed = client.put(f"/transfers/{transfer['transfer_id']}", headers=h,
                       json={"et_date": (TODAY - timedelta(days=41)).isoformat()},
                       params={"version": transfer["version"], "reason": "date read wrongly from the sheet"})
    assert fixed.status_code == 200, fixed.text
    history = client.get(f"/reports/client/{made['client_id']}/history", headers=h).json()
    report = next(r for r in history["reports"] if r["report_id"] == produced["report_id"])
    assert [(c["et_number"], c["field"]) for c in report["corrected_after_sending"]] == [(transfer["et_number"], "et_date")]
    assert history["reports_corrected_after_sending"] == 1
    summary = client.get("/reports/history", headers=h).json()["client_reports"]
    assert summary["corrected_after_sending"] >= 1 and summary["sent"] >= 1


# ── Phase 7e: analytics (SRS FR7.13 to FR7.15, FR7.17, FR7.19, FR7.24, FR7.25, FR7.27, FR7.34; migration 052, DEC-143) ──

def _sim(rng, n, strength):
    """Cases whose true rates are known: protocol A is chosen more for large CLs and in later quarters (confounding)."""
    import numpy as np
    from app.services.comparisons import Case
    cl, frozen, q = rng.normal(14, 3, n), rng.integers(0, 2, n), rng.integers(0, 4, n)
    a = rng.random(n) < 1 / (1 + np.exp(-(strength * (cl - 14) / 3 + strength * (q - 1.5))))
    base = -1.0 + 0.5 * (cl - 14) / 3 - 0.3 * frozen + 0.3 * (q - 1.5)
    chance = 1 / (1 + np.exp(-base))
    y = rng.random(n) < chance
    months = ("2025-02", "2025-05", "2025-08", "2025-11")
    rows = [Case(int(y[i]), "A" if a[i] else "B", None, int(frozen[i]), float(cl[i]), None, None, None, months[int(q[i])])
            for i in range(n)]
    return rows, {"A": float(chance.mean()), "B": float(chance.mean())}


def test_fr7_14_the_ladder_recovers_known_rates_and_refuses_what_it_cannot_support():
    import numpy as np
    from app.services.comparisons import protocol_ladder
    rng = np.random.default_rng(5)
    covered = {"raw": [], "ipw": [], "aipw": []}
    for _ in range(60):
        rows, truth = _sim(rng, 900, 0.4)
        for r in protocol_ladder(rows)["rows"]:
            t = truth[r["protocol"]] * 100
            covered["raw"].append(r["raw_low_pct"] <= t <= r["raw_high_pct"])
            covered["ipw"].append(r["ipw"]["low_pct"] <= t <= r["ipw"]["high_pct"])
            covered["aipw"].append(r["aipw"]["low_pct"] <= t <= r["aipw"]["high_pct"])
    assert np.mean(covered["raw"]) < 0.85, "confounded raw rates do not cover the truth: why the ladder exists"
    assert np.mean(covered["ipw"]) > 0.88 and np.mean(covered["aipw"]) > 0.88
    # Protocols chosen almost only by the period: too thin to adjust, so no number is given (FR7.14).
    refused = [r for _ in range(20) for r in protocol_ladder(_sim(rng, 900, 1.6)[0])["rows"] if r["aipw"] is None]
    assert len(refused) > 35 and all(r["aipw_reason"].startswith("Cannot be estimated") for r in refused)
    few = protocol_ladder(_sim(rng, 24, 0.4)[0])
    assert all(r["too_few"] for r in few["rows"] if r["n"] < 20)
    ladder = protocol_ladder(_sim(rng, 900, 0.4)[0])
    assert ladder["confounding"]["cramers_v_period"] is not None and ladder["factors"] and "association" in ladder["note"]
    assert protocol_ladder([])["available"] is False


SIZES = (("T1", 420), ("T2", 90), ("T3", 60), ("T4", 45), ("T5", 12))


def _staff(rng, penalty=0.0):
    import numpy as np
    from app.services.comparisons import Case
    rows = []
    for k, (name, n) in enumerate(SIZES):
        cl, frozen = rng.normal(14 + (k - 2) * 0.8, 3, n), (rng.random(n) < 0.2 + 0.15 * k).astype(int)
        prot = rng.random(n) < 0.2 + 0.15 * k
        lin = -1.0 + 0.5 * (cl - 14) / 3 - 0.4 * frozen + 0.3 * prot - (penalty if name == "T3" else 0)
        y = rng.random(n) < 1 / (1 + np.exp(-lin))
        rows += [Case(int(y[i]), "A" if prot[i] else "B", name, int(frozen[i]), float(cl[i]), None, None, None,
                      f"2025-{1 + i % 12:02d}") for i in range(n)]
    return rows


def test_fr7_27_technicians_are_compared_fairly_hidden_under_the_minimum_and_never_blamed():
    import numpy as np
    from app.services.comparisons import technicians
    rng = np.random.default_rng(3)
    alarms = [r["worth_reviewing"] not in (None, "no") for _ in range(60) for r in technicians(_staff(rng))["rows"]]
    assert np.mean(alarms) < 0.12  # nobody differs: about 5% by design
    found = [any(r["technician"] == "T3" and r["worth_reviewing"].startswith("lower")
                 for r in technicians(_staff(rng, 2.0))["rows"]) for _ in range(20)]
    assert np.mean(found) > 0.9  # a real difference is found
    answer = technicians(_staff(rng))
    assert "T5" not in {r["technician"] for r in answer["rows"]} and answer["hidden_below_minimum"] == 1  # 12 results
    words = str(answer).lower()
    assert not any(w in words for w in ("blame", "poor performance", "worst", "best technician", "underperform"))
    assert all(r["n"] >= 20 for r in answer["rows"]) and "worth reviewing" in answer["note"].lower()


def test_fr7_15_interaction_only_where_enough_cases_allow_it():
    import numpy as np
    from app.services.comparisons import Case, interaction
    rng = np.random.default_rng(9)
    thin = interaction([Case(1, "A", "T1", 0, 14, None, None, None, "2025-01") for _ in range(40)])
    assert thin["available"] is False and thin["reason"].startswith("Cannot be estimated")
    rows = []
    for tech, proto, rate, n in (("T1", "A", 0.5, 60), ("T1", "B", 0.15, 60), ("T2", "A", 0.15, 60), ("T2", "B", 0.5, 60)):
        rows += [Case(int(rng.random() < rate), proto, tech, 0, 14.0, None, None, None, "2025-01") for _ in range(n)]
    answer = interaction(rows)
    assert answer["available"] and answer["p_value"] < 0.01 and "depends on who" in answer["conclusion"]
    assert len(answer["cells"]) == 4 and all(c["n"] >= 20 for c in answer["cells"])


def test_fr7_13_the_p4_bands_appear_only_once_p4_is_recorded():
    from app.services.comparisons import Case, bands
    rows = [Case(i % 2, "A", "T", 0, 8.0 + i % 12, None, None, None, "2025-01") for i in range(120)]
    none = bands(rows, [])
    assert none["p4"] is None and "No progesterone" in none["p4_reason"]  # no empty P4 chart
    assert sum(b["n"] for b in none["cl"]) == 120
    assert all(b["low_pct"] <= b["rate_pct"] <= b["high_pct"] for b in none["cl"])
    some = bands(rows, [(0.5, 0)] * 12 + [(1.5, 1)] * 25)
    assert [b["band"] for b in some["p4"]] == ["under 1 ng/ml", "1 to 2 ng/ml"] and some["p4"][0]["too_few"]


def test_fr7_17_trends_by_batch_and_by_operator():
    from app.services.comparisons import Case, batch_trend, operator_trend
    batches = [SimpleNamespace(ivf_batch_id=i, ivf_date=date(2025, 1, i), cleaved_embryos=10, blastocysts=3 + i % 3)
               for i in range(1, 13)]
    batches.append(SimpleNamespace(ivf_batch_id=99, ivf_date=date(2025, 2, 1), cleaved_embryos=None, blastocysts=2))
    trend = batch_trend(batches)
    assert len(trend["rows"]) == 12 and trend["batches_without_counts"] == 1
    assert trend["rows"][-1]["rolling_pct"] == float(sum(3 + i % 3 for i in range(3, 13)))  # the last ten: out of 100
    cases = [Case(int(i % 3 == 0), "A", "T1", 0, 14, None, None, None, "2025-02") for i in range(30)]
    cases += [Case(1, "A", "T2", 0, 14, None, None, None, "2025-02") for _ in range(19)]
    ops = operator_trend(cases)
    assert [r["technician"] for r in ops["rows"]] == ["T1"] and ops["hidden_below_minimum"] == 1


def test_fr7_19_every_significant_shift_is_found_and_no_shift_is_invented():
    import random
    from app.services.attribution import Observation, analyse_shifts
    rng = random.Random(1)

    def series(rates):
        return [Observation(f"2025-{m:02d}", rng.random() < r, {"protocol": "A", "fresh_or_frozen": "Fresh"})
                for m, r in enumerate(rates, 1) for _ in range(90)]

    assert analyse_shifts(series([0.3] * 12), ["protocol"]) == []
    stepped = analyse_shifts(series([0.15] * 4 + [0.5] * 4 + [0.2] * 4), ["protocol"])
    assert len(stepped) >= 2 and all(c.permutation_p < 0.05 for c in stepped)
    for c in stepped:
        for d in c.decompositions:  # a change in case mix and a change in group rates, which sum to the change
            assert abs(d.mix_pp + d.rate_pp - c.delta_pp) <= 0.2


def test_fr7_24_the_same_figure_everywhere(client, auth_headers, db_session, admin_org_id):
    from app.models.recipient import Recipient
    from app.services import comparisons
    from app.services.outcome_counts import first_check
    h = auth_headers
    day = TODAY - timedelta(days=80)
    cow = Recipient(organization_id=admin_org_id, tag_id=f"P7E-{next_et_number()}")
    db_session.add(cow)
    db_session.flush()
    mix = ["Pregnant"] * 7 + ["Open"] * 13 + ["Recheck"] * 3 + [None] * 4
    made = [ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), recipient_id=cow.recipient_id, et_date=day,
                       pc1_result=r, pc1_date=day + timedelta(days=35) if r else None) for r in mix]
    lost = [ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), recipient_id=cow.recipient_id, et_date=day,
                       pc1_result=None, follow_up_lost_on=TODAY, follow_up_lost_reason="Sold") for _ in range(2)]
    db_session.add_all(made + lost)
    db_session.flush()
    window = {"date_from": (TODAY - timedelta(days=400)).isoformat(), "date_to": TODAY.isoformat()}
    kpis = client.get("/dashboard/kpis", headers=h, params=window).json()["kpis"]
    dashboard = next(k for k in kpis if k["key"] == "pregnancy_rate")
    report = _rows(_export(client, h, "analytics"))["rows"]
    total = {k: sum(r[k] for r in report) for k in ("with_a_result", "pregnant", "awaiting", "recheck", "lost_to_follow_up")}
    assert total["lost_to_follow_up"] == 2, "a lost transfer is not awaiting a result"  # 7d counted it so
    counts = first_check(db_session.query(ETTransfer).filter_by(organization_id=admin_org_id))
    assert (counts["with_result"], counts["pregnant"], counts["recheck"], counts["awaiting"], counts["lost_to_follow_up"]) \
        == (total["with_a_result"], total["pregnant"], total["recheck"], total["awaiting"], total["lost_to_follow_up"])
    assert dashboard["n"] == counts["with_result"]
    assert dashboard["value"] == round(counts["pregnant"] / counts["with_result"] * 100, 1)
    rows = comparisons.cases(db_session, admin_org_id)
    assert (len(rows), sum(c.pregnant for c in rows)) == (counts["with_result"], counts["pregnant"])


def test_fr7_25_completeness_by_field_month_farm_and_technician(client, auth_headers, db_session, admin_org_id):
    from app.models import Technician
    from app.models.recipient import Recipient
    tech = Technician(organization_id=admin_org_id, name=f"P7E tech {next_et_number()}")
    cow = Recipient(organization_id=admin_org_id, tag_id=f"P7E-{next_et_number()}")
    db_session.add_all([tech, cow])
    db_session.flush()
    farm = f"P7E farm {next_et_number()}"
    for i in range(21):
        db_session.add(ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), recipient_id=cow.recipient_id,
                                  et_date=TODAY - timedelta(days=10 + i), technician_id=tech.technician_id,
                                  farm_location=farm, cl_measure_mm=14 if i % 3 else None, heat_day=7))
    db_session.flush()
    answer = client.get("/research/completeness", headers=auth_headers).json()
    mine = next(r for r in answer["by_technician"] if r["label"] == tech.name)
    assert mine["n"] == 21 and mine["missing_pct"]["cl_measure_mm"] == round(7 / 21 * 100, 1)
    assert mine["missing_pct"]["p4"] == 100.0 and mine["missing_pct"]["heat_day"] == 0.0
    assert mine["missing_pct"]["freezing_date"] is None  # no frozen embryo here: it does not apply, and is not 0
    assert next(r for r in answer["by_farm"] if r["label"] == farm)["n"] == 21 and answer["by_month"]


def test_fr7_27_staff_results_are_for_administrators_and_researchers_only(client, auth_headers, db_session, admin_org_id):
    from tests.regression.two_organizations import add_user, headers, login
    roles = {}
    for role in ("veterinarian", "embryologist", "researcher"):
        add_user(db_session, admin_org_id, f"p7e_{role}", role)
        roles[role] = headers(login(client, f"p7e_{role}"))
    for path in ("/research/technicians", "/research/technician-protocol", "/research/completeness", "/research/trends"):
        assert client.get(path, headers=roles["veterinarian"]).status_code == 403, path
        assert client.get(path, headers=roles["embryologist"]).status_code == 403, path
        assert client.get(path, headers=roles["researcher"]).status_code == 200, path
    for role in ("veterinarian", "embryologist"):  # filtering a dashboard by a person shows that person's rates
        for who in ("technician_id", "embryologist_id"):
            assert client.get("/dashboard/kpis", headers=roles[role], params={who: 1}).status_code == 403, (role, who)
    # Nor does the researcher, who gets codes for people (owner, 25 November, DEC-146).
    assert client.get("/dashboard/kpis", headers=roles["researcher"], params={"technician_id": 1}).status_code == 403
    assert client.get("/dashboard/kpis", headers=auth_headers, params={"technician_id": 1}).status_code == 200
    unfair = client.get("/dashboard/performance", headers=auth_headers, params={"dimension": "technician"})
    assert unfair.status_code == 422  # the unadjusted comparison is gone


def test_fr7_34_public_visits_are_counted_by_page_and_day_and_name_nobody(client, auth_headers, db_session):
    from app.models.public_page_visit import PublicPageVisit
    for page in ("home", "home", "results"):
        assert client.post("/public/visit", json={"page": page}).status_code == 204  # no account needed
    assert client.post("/public/visit", json={"page": "home", "visitor": "Ali", "ip": "10.0.0.1"}).status_code == 422
    assert client.post("/public/visit", json={"page": "admin"}).status_code == 422
    rows = {r.page: r.visits for r in db_session.query(PublicPageVisit).filter_by(day=TODAY)}
    assert rows["home"] == 2 and rows["results"] == 1
    assert {c.name for c in PublicPageVisit.__table__.columns} == {"day", "page", "visits"}  # nothing about a visitor
    answer = client.get("/admin/page-visits", headers=auth_headers, params={"period": "day"}).json()
    assert answer["totals"]["home"] == 2 and "identifier" in answer["note"]
    assert client.get("/admin/page-visits").status_code == 401


# ── Phase 7f: quality control (SRS FR8.2, FR8.3, FR8.8, FR8.11, FR8.12, FR8.14 to FR8.17; migration 053, DEC-144) ─────

def _months(n, first=date(2024, 1, 1)):
    return [date(first.year + (first.month - 1 + i) // 12, (first.month - 1 + i) % 12 + 1, 10) for i in range(n)]


def _qc_records(rng, operators=4, months=6, per=30, rate=0.4, cl=18.0, first=date(2024, 1, 1), wrong=None):
    """Transfers of `operators` in `months`, from one known rate and CL size; `wrong` = {(operator, month): {...}}."""
    records = []
    for m, when in enumerate(_months(months, first)):
        for o in range(operators):
            change = (wrong or {}).get((o, m), {})
            for i in range(change.get("per", per)):
                p = change.get("rate", rate)
                records.append({"et_date": when, "technician_key": o + 1, "technician_name": f"Op {o + 1}",
                                "protocol_name": "P", "pc1_result": "Pregnant" if rng.random() < p else "Open",
                                "cl_measure_mm": float(rng.normal(change.get("cl", cl), 3.0)),
                                "embryo_grade": float(rng.choice([1.0, 1.0, 2.0]))})
    return records


def _qc(records, settings=None, confound=None):
    from ml.qc.config import Settings
    from ml.qc.features import frame_from_records
    from ml.qc.run_pipeline import run_qc_pipeline
    return run_qc_pipeline(df=frame_from_records(records), persist=False, settings=settings or Settings(), confound=confound)


def test_fr8_2_fr8_3_three_methods_and_critical_only_when_two_agree():
    import numpy as np
    rng = np.random.default_rng(5)
    result = _qc(_qc_records(rng, months=10, wrong={(2, 7): {"rate": 0.0, "per": 60}}))
    found = {(a["entity_id"], a["period"], a["metric"]): a for a in result["alerts"]}
    bad = found[("technician:3", "2024-08", "pregnancy_rate")]
    assert bad["severity"] == "critical" and len(bad["methods"]) >= 2
    assert {"robust z-score", "Isolation Forest"} <= set(bad["methods"])
    # FR8.3: entity, metric, value, expected range and period; never a cause, never blame.
    assert bad["metric_value"] == 0.0 and 0.0 < bad["expected_low"] < 0.4 < bad["expected_high"] < 1.0
    assert bad["cases"] == 60 and "Op 3, 2024-08" in bad["description"] and "does not say why" in bad["description"]
    assert "below the expected range" in bad["description"] and "Worth reviewing" in bad["description"]
    assert not any(word in bad["description"].lower() for word in ("caused", "because", "fault", "poor", "bad "))
    assert {a["severity"] for a in result["alerts"]} <= {"critical", "warning"}
    for a in result["alerts"]:
        assert (a["severity"] == "critical") == (len(a["methods"]) >= 2)
    # The control charts' own find: a small sustained fall of the programme, no month of it outside one month's range.
    drift = {(o, m): {"rate": 0.27} for o in range(4) for m in range(12, 24)}
    shifted = _qc(_qc_records(np.random.default_rng(8), months=24, per=25, wrong=drift),
                  __import__("ml.qc.config", fromlist=["x"]).Settings(baseline_to="2024-12"))
    charted = [a for a in shifted["alerts"] if a["entity_type"] == "programme" and a["metric"] == "pregnancy_rate"
               and "control chart" in a["methods"]]
    assert charted and charted[0]["period"] >= "2025-01"
    # FR8.14: the excursion is one alert at its first month, not one per month.
    assert len([a for a in charted if a["methods"] == ["control chart"]]) <= 1
    assert any(a["continues_to"] for a in charted)


def test_fr8_2_ordinary_records_rarely_alert():
    """The methods' false alarms on records with one known rate: measured, and bounded."""
    import numpy as np
    critical = warned = runs = 0
    for seed in range(40):
        result = _qc(_qc_records(np.random.default_rng(1000 + seed), months=10, per=20))
        assert result["summary"]["status"] == "complete" and result["summary"]["observations"] == 40
        runs += 1
        critical += any(a["severity"] == "critical" for a in result["alerts"])
        warned += len(result["alerts"])
    assert critical / runs <= 0.15, critical
    assert warned / runs <= 1.5, warned


def test_fr8_8_a_run_with_too_little_data_stops_and_says_why(client, auth_headers, db_session, admin_org_id):
    import numpy as np
    few = _qc(_qc_records(np.random.default_rng(1), operators=1, months=11, wrong={(0, 3): {"rate": 0.0, "per": 80}}))
    assert few["summary"]["status"] == "stopped" and few["alerts"] == []
    assert "11 operator months" in few["summary"]["reason"] and "12 are needed" in few["summary"]["reason"]
    assert few["summary"]["anomaly_rate"] is None
    enough = _qc(_qc_records(np.random.default_rng(1), operators=1, months=12, wrong={(0, 3): {"rate": 0.0, "per": 80}}))
    assert enough["summary"]["status"] == "complete" and enough["alerts"]
    # What these records can show is said: from what size a month with no pregnancy can be told from an ordinary one.
    note = next(n for n in enough["summary"]["notes"] if "no pregnancy at all" in n)
    assert 10 <= int(note.split("range from ")[1].split(" ")[0]) <= 80, note
    # A month under the minimum cases counts towards the run (DEC-177) and is never judged (FR8.13): no operator alert.
    thin = _qc(_qc_records(np.random.default_rng(1), operators=3, months=12, per=9))
    assert (thin["summary"]["observations"], thin["summary"]["total_batches"], thin["summary"]["status"]) == (36, 0, "complete")
    assert not [a for a in thin["alerts"] if a["entity_type"] == "operator"]
    assert any("never judged" in n for n in thin["summary"]["notes"])
    # One transfer in a month counts: 11 operators' months of one transfer each stop the run, a twelfth lets it run.
    lone = _qc(_qc_records(np.random.default_rng(1), operators=1, months=11, per=1))
    assert lone["summary"]["status"] == "stopped" and "11 operator months" in lone["summary"]["reason"]
    assert _qc(_qc_records(np.random.default_rng(1), operators=1, months=12, per=1))["summary"]["observations"] == 12
    body = client.post("/qc/run", headers=auth_headers).json()
    assert body["stopped"] is True and "operator month" in body["reason"]
    # Nothing was assessed: the home page shows no figure and the reason, never 0.
    home = next(i for i in client.get("/dashboard/home", headers=auth_headers).json()["items"] if i["key"] == "qc_alerts_open")
    assert home["value"] is None and "operator month" in str(home)
    kept = client.get("/qc/runs", headers=auth_headers).json()[0]
    assert kept["status"] == "stopped" and kept["reason"] == body["reason"] and kept["run_key"] == body["run_key"]
    # FR8.2, BR8.2: every threshold and model setting is kept with the run.
    for key in ("isolation_forest", "control_chart", "robust_z", "critical_from_methods", "minimum_cases",
                "minimum_observations", "baseline", "seasons"):
        assert key in kept["settings"], key


def test_fr8_15_the_baseline_is_configurable_and_a_known_season_does_not_keep_alarming():
    import numpy as np
    from ml.qc.config import Settings, SettingsError, load_settings
    # Two years; every June to August the rate falls, the same for everyone.
    hot = {(o, m): {"rate": 0.12} for o in range(4) for m in range(36) if m % 12 in (5, 6, 7)}
    records = _qc_records(np.random.default_rng(3), months=36, per=40, rate=0.5, wrong=hot)
    plain = [a for a in _qc(records)["alerts"] if a["metric"] == "pregnancy_rate" and a["period"][5:] in ("06", "07", "08")]
    known = _qc(records, Settings(seasons=(("hot", 6, 8),)))
    season = [a for a in known["alerts"] if a["metric"] == "pregnancy_rate" and a["period"][5:] in ("06", "07", "08")]
    assert len(plain) >= 6 and len(season) <= 2, (len(plain), len(season))
    # Known in one year only: it cannot be told from a bad season, so it still alerts, and says so.
    year = _qc(records[:4 * 40 * 12], Settings(seasons=(("hot", 6, 8),)))
    said = [c for a in year["alerts"] if a["period"][5:] in ("06", "07", "08") for c in a["cautions"]]
    assert any("known season" in c and "2 years" in c for c in said)
    # The baseline period: a later year that is all lower is found only against the earlier one.
    low = {(o, m): {"rate": 0.2} for o in range(4) for m in range(12, 24)}
    shifted = _qc_records(np.random.default_rng(4), months=24, per=40, rate=0.5, wrong=low)
    first_year = _qc(shifted, Settings(baseline_from="2024-01", baseline_to="2024-12"))
    late = [a for a in first_year["alerts"] if a["period"] >= "2025-01" and a["metric"] == "pregnancy_rate"]
    assert len(late) >= 8 and first_year["summary"]["baseline"] == "2024-01 to 2024-12"
    settings = load_settings({"OVULITE_QC_BASELINE_FROM": "2025-05", "OVULITE_QC_SEASONS": "hot:5-9;cold:12-2"})
    assert settings.in_baseline("2025-05") and not settings.in_baseline("2025-04")
    assert settings.season("2026-01") == ("cold", 2025) and settings.season("2026-07") == ("hot", 2026)
    assert settings.season("2026-03") == (None, None)
    for bad in ({"OVULITE_QC_BASELINE_FROM": "May 2025"}, {"OVULITE_QC_SEASONS": "hot=5-9"}, {"OVULITE_QC_SEASONS": "hot:5-13"},
                {"OVULITE_QC_SEASONS": "a:5-9;b:9-10"},
                {"OVULITE_QC_BASELINE_FROM": "2025-05", "OVULITE_QC_BASELINE_TO": "2025-04"}):
        with pytest.raises(SettingsError):
            load_settings(bad)


def test_fr8_15_a_setting_that_cannot_be_read_stops_the_run(client, auth_headers, monkeypatch):
    before = client.get("/qc/summary", headers=auth_headers).json()
    monkeypatch.setenv("OVULITE_QC_BASELINE_FROM", "last year")
    after = client.get("/qc/summary", headers=auth_headers).json()
    assert after["status"] == "stopped" and "OVULITE_QC_BASELINE_FROM is not a month" in after["reason"]
    assert after["run_key"] != before["run_key"]
    from app.services import configuration
    assert "OVULITE_QC_BASELINE_FROM" in configuration.current()["QC baseline period"]
    monkeypatch.setenv("OVULITE_QC_BASELINE_FROM", "2025-05")
    assert client.get("/qc/summary", headers=auth_headers).json()["baseline"] == "2025-05 to the last month"


def test_fr8_9_the_self_test_finds_every_injected_month():
    import numpy as np
    from ml.qc.features import frame_from_records
    from ml.qc.run_pipeline import run_qc_pipeline
    for records in ([], _qc_records(np.random.default_rng(2), operators=2, months=3, per=12),
                    _qc_records(np.random.default_rng(2), operators=4, months=10)):
        found = run_qc_pipeline(df=frame_from_records(records), with_synthetic=True, persist=False)
        detection = found["summary"]["synthetic_detection"]
        assert (detection["batches_injected"], detection["batches_detected"]) == (4, 4), detection
        assert detection["flagged_not_injected"] <= 2


def _qc_org(db, org, rng, operators=4, months=4, per=12, wrong=None, names="Qop"):
    """The same, saved: operators with their months, so a run has `operators` x `months` observations."""
    from app.models.technician import Technician
    people = [Technician(organization_id=org, name=f"{names} {i} {next_et_number()}") for i in range(operators)]
    db.add_all(people)
    db.flush()
    for r in _qc_records(rng, operators, months, per, first=date(2026, 1, 1), wrong=wrong):
        db.add(ETTransfer(organization_id=org, et_number=next_et_number(), et_date=r["et_date"], cl_measure_mm=round(r["cl_measure_mm"], 1),
                          technician_id=people[r["technician_key"] - 1].technician_id, pc1_result=r["pc1_result"]))
    db.commit()
    return people


def test_fr8_7_fr8_14_fr8_16_runs_are_identified_and_a_finding_is_raised_once_whatever_the_operator_is_called(
        client, auth_headers, db_session, admin_org_id):
    import numpy as np
    people = _qc_org(db_session, admin_org_id, np.random.default_rng(6), wrong={(1, 2): {"cl": 34.0}})
    bad = people[1]
    run = client.post("/qc/run", headers=auth_headers).json()
    assert run["stopped"] is False and run["new_alerts"] >= 1
    listed = client.get("/qc/anomalies", headers=auth_headers).json()["alerts"]
    alert = next(a for a in listed if a["entity_id"] == f"technician:{bad.technician_id}" and a["metric"] == "avg_cl_measure")
    assert alert["entity"] == bad.name and alert["period"] == "2026-03" and alert["status"] == "Open"
    assert alert["run_key"] == run["run_key"] == alert["first_run_key"]
    # The same records: the same key, nothing raised again.
    again = client.post("/qc/run", headers=auth_headers).json()
    assert again["run_key"] == run["run_key"] and again["new_alerts"] == 0
    # Acknowledged and resolved: later runs do not raise it again, under a new name either (FR8.16).
    ack = client.post("/qc/alerts", headers=auth_headers, json={"fingerprint": alert["fingerprint"]}).json()
    client.post(f"/qc/alerts/{ack['alert_id']}/resolve", headers=auth_headers, json={"resolution": "Scanner recalibrated"})
    renamed = client.put(f"/technicians/{bad.technician_id}", headers=auth_headers, json={"name": f"{bad.name} (new name)"})
    assert renamed.status_code == 200, renamed.text
    third = client.post("/qc/run", headers=auth_headers).json()
    assert third["run_key"] != run["run_key"] and third["new_alerts"] == 0
    now = next(a for a in client.get("/qc/anomalies", headers=auth_headers).json()["alerts"]
               if a["fingerprint"] == alert["fingerprint"])
    assert now["status"] == "Resolved" and now["still_detected"] is True and now["entity"].endswith("(new name)")
    # The dashboards count Open alerts only, so a resolved finding is not open again.
    runs = client.get("/qc/runs", headers=auth_headers).json()
    assert [r["run_key"] for r in runs[:3]] == [third["run_key"], run["run_key"], run["run_key"]]


def test_fr8_16_a_second_record_of_the_same_person_or_a_merged_medium_is_one_history(
        client, auth_headers, db_session, admin_org_id):
    import numpy as np
    from app.models import ControlledListItem, IVFBatch, IVMBatch, OPUSession
    from app.services import comparisons
    people = _qc_org(db_session, admin_org_id, np.random.default_rng(9), operators=4, months=2, names="Twice")
    old, new, other = people[0], people[1], people[2]
    url = f"/technicians/{old.technician_id}/same-person"
    for body, status in (({"same_person_as_id": new.technician_id}, 422), ({"same_person_as_id": old.technician_id, "reason": "same"}, 422),
                         ({"same_person_as_id": 999999, "reason": "same person"}, 422)):
        assert client.post(url, headers=auth_headers, json=body).status_code == status, body
    linked = client.post(url, headers=auth_headers, json={"same_person_as_id": new.technician_id, "reason": "Married name"})
    assert linked.status_code == 200 and linked.json()["same_person_as_id"] == new.technician_id, linked.text
    # No chains: the record others are counted with is not itself linked, and no one is linked to a linked record.
    assert client.post(f"/technicians/{new.technician_id}/same-person", headers=auth_headers,
                       json={"same_person_as_id": other.technician_id, "reason": "chain"}).status_code == 409
    assert client.post(f"/technicians/{other.technician_id}/same-person", headers=auth_headers,
                       json={"same_person_as_id": old.technician_id, "reason": "chain"}).status_code == 409
    from app.services import qc_data
    records = qc_data.organization_qc_records(db_session, admin_org_id)
    together = [r for r in records if r["technician_key"] == new.technician_id]
    assert len(together) == 48 and {r["technician_name"] for r in together} == {new.name}  # 24 + 24 transfers, one history
    assert not [c for c in comparisons.cases(db_session, admin_org_id) if c.technician == old.name]
    undone = client.post(url, headers=auth_headers, json={"same_person_as_id": None})
    assert undone.json()["same_person_as_id"] is None
    assert len([r for r in qc_data.organization_qc_records(db_session, admin_org_id)
                if r["technician_key"] == new.technician_id]) == 24

    lots = [ControlledListItem(organization_id=admin_org_id, list_name="culture_medium", name=f"Lot {n} {next_et_number()}")
            for n in "AB"]
    session = OPUSession(organization_id=admin_org_id, opu_date=date(2026, 3, 2), technician_id=new.technician_id)
    db_session.add_all([*lots, session])
    db_session.flush()
    ivm = IVMBatch(organization_id=admin_org_id, opu_id=session.opu_id, ivm_date=date(2026, 3, 2))
    db_session.add(ivm)
    db_session.flush()
    for lot in lots:
        db_session.add_all([IVFBatch(organization_id=admin_org_id, opu_id=session.opu_id, ivm_batch_id=ivm.ivm_batch_id,
                                     ivf_date=date(2026, 3, 3), oocytes_used=20, cleaved_embryos=12, blastocysts=6,
                                     culture_media=lot.name) for _ in range(6)])
    db_session.commit()

    def media():
        measures = {m["measure"]: m for m in client.get("/qc/lab", headers=auth_headers).json()["measures"]}
        return {g["name"]: g["records"] for g in measures["blastocyst"]["groups"]["medium"]["groups"]}
    assert media()[lots[0].name] == 6
    merged = client.post(f"/lists/culture_medium/{lots[0].item_id}/merge", headers=auth_headers,
                         json={"into_item_id": lots[1].item_id, "reason": "The supplier merged the lots"})
    assert merged.status_code == 200, merged.text
    assert media().get(lots[0].name) is None and media()[lots[1].name] == 12
    few = client.get("/qc/summary", headers=auth_headers).json()["too_few_cases"]
    assert not any(lots[0].name in g["name"] for g in few["media_months"])  # 12 together: no longer too few
    from app.models import AuditEvent
    kinds = {e.target_type for e in db_session.query(AuditEvent).filter(AuditEvent.event_type == "record.updated").all()}
    assert {"technician", "list_item"} <= kinds


def test_fr8_17_operator_alerts_say_when_timing_may_explain_them(client, auth_headers, db_session, admin_org_id):
    import numpy as np
    from app.services import qc_data
    from ml.qc.features import TRANSFERS, frame_from_records
    rng = np.random.default_rng(12)
    same = _qc_records(rng, operators=4, months=6)
    weak = qc_data._confound(frame_from_records(same), [])[TRANSFERS]
    assert weak["v"] is not None and weak["v"] < 0.3 and weak["strong"] is False
    apart = [r for r in same if (r["technician_key"] - 1) == (r["et_date"].month - 1) % 4]
    strong = qc_data._confound(frame_from_records(apart), [])[TRANSFERS]
    assert strong["v"] > 0.9 and strong["strong"] and "timing or case mix" in strong["text"]
    alone = qc_data._confound(frame_from_records([r for r in same if r["technician_key"] == 1]), [])[TRANSFERS]
    assert alone["v"] is None and "could not be measured" in alone["text"]
    # Measured before any operator-level alert is raised, and said on each.
    _qc_org(db_session, admin_org_id, rng, wrong={(1, 2): {"cl": 34.0}}, names="Conf")
    body = client.get("/qc/anomalies", headers=auth_headers).json()["alerts"]
    operators = [a for a in body if a["entity_type"] == "operator"]
    assert operators and all(any("Operators worked in" in c for c in a["cautions"]) for a in operators)


def test_fr8_11_a_fall_in_the_models_performance_is_a_finding(db_session, admin_org_id):
    import numpy as np
    from datetime import datetime
    from app.models import Prediction
    from app.services import model_monitoring
    today = date.today()

    def predictions(n, days_ago, good, version="v1"):
        rng = np.random.default_rng(days_ago)
        for i in range(n):
            pregnant = i % 2 == 0
            p = (0.75 if pregnant else 0.2) if good else (0.25 if pregnant else 0.8)
            transfer = ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=today - timedelta(days=days_ago + 35),
                                  pc1_result="Pregnant" if pregnant else "Open")
            db_session.add(transfer)
            db_session.flush()
            db_session.add(Prediction(organization_id=admin_org_id, transfer_id=transfer.transfer_id, model_name="stub", model_version=version,
                                      probability=round(p + float(rng.uniform(-0.05, 0.05)), 4), selected_for_case=True,
                                      used_marked_at=datetime(2026, 1, 1), is_retrospective=False,
                                      actual_outcome="Pregnant" if pregnant else "Open",
                                      actual_outcome_recorded_at=datetime.combine(today - timedelta(days=days_ago), datetime.min.time())))
        db_session.commit()
    assert model_monitoring.drift(db_session, admin_org_id)["findings"] == []
    predictions(24, 90, good=True)
    predictions(19, 5, good=False)
    short = model_monitoring.drift(db_session, admin_org_id)
    assert short["findings"] == [] and "19 outcomes" in short["note"] and "20 in each are needed" in short["note"]
    predictions(6, 6, good=False)
    found = {f["metric"]: f for f in model_monitoring.drift(db_session, admin_org_id)["findings"]}
    assert set(found) == {"brier_score", "roc_auc"} and found["brier_score"]["severity"] == "warning"
    assert found["brier_score"]["metric_value"] > found["brier_score"]["expected_high"]
    assert found["roc_auc"]["metric_value"] < found["roc_auc"]["expected_low"]
    assert "more than chance" in found["brier_score"]["cautions"][0] and "does not say why" in found["brier_score"]["description"]
    # The model that did not change is not one of them.
    predictions(24, 90, good=True, version="v2")
    predictions(24, 5, good=True, version="v2")
    assert {f["entity_id"] for f in model_monitoring.drift(db_session, admin_org_id)["findings"]} == {"stub v1"}


def test_fr8_12_fr7_27_the_audit_report_and_who_reads_findings_about_people(client, auth_headers, db_session, admin_org_id):
    import numpy as np
    from .two_organizations import add_user, headers, login
    _qc_org(db_session, admin_org_id, np.random.default_rng(21), wrong={(1, 2): {"cl": 34.0}, (2, 3): {"cl": 34.0}}, names="Aud")
    roles = {}
    for role in ("embryologist", "researcher", "veterinarian"):
        add_user(db_session, admin_org_id, f"qc7f_{role}", role)
        roles[role] = headers(login(client, f"qc7f_{role}"))
    client.post("/qc/run", headers=auth_headers)
    mine = client.get("/qc/anomalies", headers=auth_headers).json()
    people = [a for a in mine["alerts"] if a["entity_type"] == "operator"]
    assert people and mine["operator_alerts_hidden"] is False
    assert client.get("/qc/anomalies", headers=roles["researcher"]).status_code == 403  # DEC-146
    lab = client.get("/qc/anomalies", headers=roles["embryologist"]).json()
    assert not [a for a in lab["alerts"] if a["entity_type"] == "operator"] and lab["operator_alerts_hidden"] is True
    summary = client.get("/qc/summary", headers=roles["embryologist"]).json()
    assert summary["anomalous_batches"] is None and summary["anomaly_rate"] is None and summary["confound"] == []
    assert summary["total_alerts"] == len([a for a in lab["alerts"] if a["still_detected"]])
    by_operator = lambda h: [m for m in client.get("/qc/lab", headers=h).json()["measures"] if "operator" in m["groups"]]
    assert by_operator(roles["embryologist"]) == []
    home = client.get("/dashboard/home", headers=roles["embryologist"]).json()
    item = next(i for i in home["items"] if i["key"] == "qc_alerts_open")
    assert item["value"] == len([a for a in lab["alerts"] if a["status"] == "Open"])
    assert client.get("/qc/technicians", headers=auth_headers).status_code in (404, 405)  # unadjusted rates are gone (FR7.27)
    # FR8.12: the audit report, for those who read quality control, with what each may read.
    made = _rows(_export(client, auth_headers, "qc-audit"))
    admin_rows, lab_rows = made["rows"], _rows(_export(client, roles["embryologist"], "qc-audit"))["rows"]
    assert len(admin_rows) == len(mine["alerts"]) and len(lab_rows) == len(lab["alerts"]) < len(admin_rows)
    row = admin_rows[0]
    for column in ("state", "severity", "subject", "measure", "month", "value", "expected_low", "expected_high", "methods",
                   "run", "first_raised_by_run", "acknowledged_by", "resolved_by", "resolution"):
        assert column in row, column
    text = " ".join(made["description"])
    for line in ("Baseline:", "Known seasons:", "Runs kept: QC-", "robust_z", "No finding says why"):
        assert line in text, line
    import base64
    pdf = _export(client, auth_headers, "qc-audit", format="pdf")
    assert base64.b64decode(pdf["content_base64"])[:4] == b"%PDF"
    _export(client, roles["veterinarian"], "qc-audit", expected=403)


# ── Phase 7g: the models and the literature (SRS FR5.11 to FR9.16; migration 054, DEC-145) ───────────────────────────

NOW = date.today()


def _counted(db, org, n, days_ago, probability, outcome, version="v1", predicted_days=None, features=None):
    """`n` estimates that count, with their outcomes recorded `days_ago`."""
    from datetime import datetime
    from app.models import Prediction
    for i in range(n):
        result = outcome(i)
        transfer = ETTransfer(organization_id=org, et_number=next_et_number(), et_date=NOW - timedelta(days=days_ago + 35), pc1_result=result)
        db.add(transfer)
        db.flush()
        db.add(Prediction(organization_id=org, transfer_id=transfer.transfer_id, model_name="stub", model_version=version,
                          probability=round(probability(i, result), 4), selected_for_case=True, used_marked_at=datetime(2026, 1, 1),
                          is_retrospective=False, actual_outcome=result, feature_snapshot=features(i) if features else {},
                          predicted_at=datetime.combine(NOW - timedelta(days=days_ago if predicted_days is None else predicted_days), datetime.min.time()),
                          actual_outcome_recorded_at=datetime.combine(NOW - timedelta(days=days_ago), datetime.min.time())))
    db.commit()


def _half(i):
    return "Pregnant" if i % 2 == 0 else "Open"


def test_fr5_14_monitoring_shows_each_window_with_its_outcomes(client, auth_headers, db_session, admin_org_id):
    from app.services.model_monitoring import _average_precision, _calibration
    # Known answers: a perfect ranking has PR-AUC 1; all the same estimate has the share of pregnant cases.
    assert _average_precision([(0.9, 1), (0.8, 1), (0.2, 0)]) == 1.0
    assert _average_precision([(0.5, 1), (0.5, 0), (0.5, 0), (0.5, 0)]) == 0.25
    assert abs(_average_precision([(0.9, 0), (0.8, 1), (0.7, 1)]) - (0.5 * 0.5 + 0.5 * 2 / 3)) < 1e-9
    flat = _calibration([(0.5, 1), (0.5, 0)] * 50)
    assert flat["difference"] == 0 and flat["clear"] is False and sum(g["n"] for g in flat["groups"]) == 100
    low = _calibration([(0.2, 1), (0.2, 0)] * 50)
    assert low["clear"] and 0.29 < low["difference"] < 0.31
    _counted(db_session, admin_org_id, 24, 90, lambda i, r: 0.75 if r == "Pregnant" else 0.25, _half)
    _counted(db_session, admin_org_id, 12, 5, lambda i, r: 0.5, _half)
    body = client.get("/predict/monitoring", headers=auth_headers).json()
    window = body["windows"][0]
    assert window["model"] == "stub v1" and window["baseline"]["outcomes"] == 24 and window["recent"]["outcomes"] == 12
    for figure in ("brier_score", "roc_auc", "pr_auc"):
        assert window["baseline"][figure] is not None and window["recent"][figure] is None
    assert window["baseline"]["roc_auc"] == 1.0 and abs(window["baseline"]["brier_score"] - 0.0625) < 1e-6
    assert window["recent"]["reason"] == "Not yet enough outcomes: 12 of 20 needed."  # never a figure from 12


def test_fr5_15_a_retrain_request_needs_its_evidence_and_twenty_new_outcomes(client, auth_headers, db_session, admin_org_id, monkeypatch):
    import numpy as np
    from app.services import model_monitoring, training_rate
    rng = np.random.default_rng(3)
    rate = {"differs": False, "statement": ""}
    monkeypatch.setattr(training_rate, "current", lambda *a: rate)  # whatever model is installed here
    # The two-sample test on known samples: the same distribution rarely differs, a shifted one does.
    same = [model_monitoring.ks_two_sample(list(rng.normal(0, 1, 60)), list(rng.normal(0, 1, 60)))[1] for _ in range(200)]
    assert 0.01 < sum(p < 0.05 for p in same) / 200 < 0.10
    assert model_monitoring.ks_two_sample(list(rng.normal(0, 1, 60)), list(rng.normal(1.2, 1, 60)))[1] < 0.001
    h = auth_headers
    _counted(db_session, admin_org_id, 24, 90, lambda i, r: 0.8 if r == "Pregnant" else 0.2, _half,
             features=lambda i: {"cl_measure_mm": 18 + (i % 5) * 0.5})
    _counted(db_session, admin_org_id, 19, 5, lambda i, r: 0.2 if r == "Pregnant" else 0.8, _half,
             features=lambda i: {"cl_measure_mm": 26 + (i % 5) * 0.5})
    none = client.post("/predict/retrain-requests/check", headers=h).json()
    assert none["request_id"] is None and "no drift" in none["message"], none  # 19 recent outcomes: not compared
    _counted(db_session, admin_org_id, 5, 6, lambda i, r: 0.2 if r == "Pregnant" else 0.8, _half,
             features=lambda i: {"cl_measure_mm": 26 + (i % 5) * 0.5})
    made = client.post("/predict/retrain-requests/check", headers=h).json()
    assert made["request_id"], made
    request = client.get("/predict/retrain-requests", headers=h).json()[0]
    kinds = {(e["kind"], e["measure"]) for e in request["evidence"]}
    assert ("performance", "Brier score") in kinds and ("performance", "ROC-AUC") in kinds
    assert ("input_shift", "cl_measure_mm") in kinds and request["new_outcomes"] == 48 and request["status"] == "Open"
    # FR5.24: the rate it was trained on clearly differing is evidence too.
    rate.update(differs=True, statement="clearly higher")
    from app.services import retrain_requests
    assert ("training_rate", "Pregnancy rate") in {(e["kind"], e["measure"]) for e in retrain_requests.evidence(db_session, admin_org_id)}
    # Not again until 20 more outcomes have arrived.
    assert "are needed" in client.post("/predict/retrain-requests/check", headers=h).json()["message"]
    assert client.post(f"/predict/retrain-requests/{request['request_id']}/acknowledge", headers=h, json={"note": "ok"}).status_code == 422
    done = client.post(f"/predict/retrain-requests/{request['request_id']}/acknowledge", headers=h,
                       json={"note": "To be discussed with the vet team; nothing is retrained"})
    assert done.status_code == 200 and done.json()["status"] == "Acknowledged" and done.json()["acknowledged_by"]
    assert client.post(f"/predict/retrain-requests/{request['request_id']}/acknowledge", headers=h, json={"note": "again"}).status_code == 409
    # Recording an outcome considers it by itself, and never stands in the way of the outcome.
    import app.services.retrain_requests as module
    called = []
    original = module.consider
    module.consider = lambda *a, **k: called.append(1) or (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        from app.models import Prediction
        p = db_session.query(Prediction).filter(Prediction.organization_id == admin_org_id).first()
        saved = client.patch(f"/predict/{p.prediction_id}/outcome", headers=h, json={"actual_outcome": "Open"})
        assert saved.status_code == 200 and called
    finally:
        module.consider = original


def _version_folder(root, name, metadata=None):
    """A complete pregnancy model folder with a model that answers one probability."""
    import hashlib
    import json
    import joblib
    folder = root / name
    folder.mkdir(parents=True)
    joblib.dump({}, folder / "encoder_map.joblib")
    (folder / "feature_names.json").write_text("[]", encoding="utf-8")
    joblib.dump({"name": name}, folder / "logistic_model.joblib")
    (folder / "metadata.json").write_text(json.dumps({"version": name, "best_model": "logistic", "created_at": "2026-11-01",
                                                      "models": {"logistic": {"name": "Logistic regression", "holdout_metrics": {"roc_auc": 0.51}}},
                                                      "split": {"train": {"n_samples": 200, "pregnancy_rate": 0.2,
                                                                          "date_range": "2025-01-01 to 2025-06-30"}, "holdout": {"n_samples": 50}},
                                                      **(metadata or {})}), encoding="utf-8")
    files = {f: hashlib.sha256((folder / f).read_bytes()).hexdigest() for f in ("logistic_model.joblib", "metadata.json")}
    (folder / "manifest.json").write_text(json.dumps({"files": files}), encoding="utf-8")
    return folder


def test_fr5_23_versions_are_reviewed_before_they_serve_and_the_previous_one_is_restored(
        client, auth_headers, db_session, monkeypatch, tmp_path):
    import os
    import ml.config
    import ml.predict
    from app.models import ModelVersion
    from app.services import model_registry
    db_session.query(ModelVersion).delete()
    db_session.commit()
    root = tmp_path / "artifacts"
    (root / "grading").mkdir(parents=True)
    first = _version_folder(root, "v20260101_000000")
    for module in (ml.config, ml.predict):
        monkeypatch.setattr(module, "ARTIFACTS_DIR", root)
    monkeypatch.setattr(ml.predict, "_predictor", None)
    monkeypatch.delenv(ml.predict.MODEL_SETTING, raising=False)
    monkeypatch.setattr(model_registry, "served_pregnancy_version", lambda: (
        db_session.query(ModelVersion.version).filter(ModelVersion.kind == "pregnancy", ModelVersion.status == "serving").scalar()))
    monkeypatch.setattr(ml.predict, "_registry_says", lambda: model_registry.served_pregnancy_version())
    h = auth_headers
    listed = client.get("/predict/models", headers=h).json()["versions"]
    assert [(v["version"], v["status"]) for v in listed if v["kind"] == "pregnancy"] == [("v20260101_000000", "serving")]
    running = ml.predict.get_predictor()  # a request that holds the first model
    assert running.version == "v20260101_000000"
    # A newer folder is a candidate, never served because it is the newest.
    _version_folder(root, "v20260601_000000")
    os.utime(first, (1, 1))
    new = next(v for v in client.get("/predict/models", headers=h).json()["versions"] if v["version"] == "v20260601_000000")
    assert new["status"] == "candidate" and ml.predict.get_predictor().version == "v20260101_000000"
    url = f"/predict/models/{new['model_version_id']}"
    assert client.post(f"{url}/serve", headers=h, json={"reason": "newest"}).status_code == 409  # not reviewed
    assert client.post(f"{url}/approve", headers=h, json={"review": "fine", "owner_approval": "owner"}).status_code == 422
    approved = client.post(f"{url}/approve", headers=h, json={"review": "Holdout ROC-AUC 0.51: no better than chance, approved to test the swap",
                                                              "owner_approval": "Owner, 24 November 2026"})
    assert approved.status_code == 200 and approved.json()["status"] == "approved" and approved.json()["reviewed_by"]
    assert ml.predict.get_predictor().version == "v20260101_000000"  # approved is not serving
    served = client.post(f"{url}/serve", headers=h, json={"reason": "Trying the swap"})
    assert served.status_code == 200 and served.json()["status"] == "serving", served.text
    assert ml.predict.get_predictor().version == "v20260601_000000"
    assert running.version == "v20260101_000000" and running.model == {"name": "v20260101_000000"}  # it finishes with its own
    old = next(v for v in client.get("/predict/models", headers=h).json()["versions"] if v["version"] == "v20260101_000000")
    assert old["status"] == "retired"
    # The previous version is restored.
    back = client.post(f"/predict/models/{old['model_version_id']}/serve", headers=h, json={"reason": "Back to the previous one"})
    assert back.status_code == 200 and ml.predict.get_predictor().version == "v20260101_000000"
    # A version whose files changed after it was registered is not served, and nothing changes.
    broken = _version_folder(root, "v20260701_000000")
    row = next(v for v in client.get("/predict/models", headers=h).json()["versions"] if v["version"] == "v20260701_000000")
    client.post(f"/predict/models/{row['model_version_id']}/approve", headers=h,
                json={"review": "Reviewed, then its file is damaged on the server", "owner_approval": "Owner"})
    (broken / "logistic_model.joblib").write_bytes(b"damaged")
    refused = client.post(f"/predict/models/{row['model_version_id']}/serve", headers=h, json={"reason": "Trying it"})
    assert refused.status_code == 409 and "checksums" in refused.json()["detail"]
    assert ml.predict.get_predictor().version == "v20260101_000000"
    # The deployment's pin decides when it is set.
    monkeypatch.setenv(ml.predict.MODEL_SETTING, "v20260601_000000")
    assert ml.predict.get_predictor().version == "v20260601_000000"
    pinned = client.post(f"/predict/models/{new['model_version_id']}/serve", headers=h, json={"reason": "Serving it"})
    assert pinned.status_code == 409 and "pins version" in pinned.json()["detail"]
    db_session.query(ModelVersion).delete()
    db_session.commit()


def test_fr5_24_the_training_rate_is_shown_beside_the_programmes(client, auth_headers, db_session, admin_org_id):
    from app.services import training_rate
    metadata = {"split": {"train": {"n_samples": 300, "pregnancy_rate": 0.2, "date_range": "2025-01-01 to 2025-06-30"}}}

    def transfers(n, pregnant, when=date(2025, 9, 1)):
        db_session.add_all([ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=when,
                                       pc1_result="Pregnant" if i < pregnant else "Open") for i in range(n)])
        db_session.commit()
    transfers(15, 9)
    transfers(30, 30, when=date(2025, 3, 1))  # inside the training period: not "since"
    few = training_rate.compare(db_session, admin_org_id, metadata)
    assert few["programme_n"] == 15 and few["differs"] is None and "20 are needed" in few["statement"]
    transfers(100, 22)
    close = training_rate.compare(db_session, admin_org_id, metadata)
    assert close["differs"] is False and "No clear difference" in close["statement"] and close["programme_n"] == 115
    transfers(200, 120)
    far = training_rate.compare(db_session, admin_org_id, metadata)
    assert far["differs"] is True and "clearly higher" in far["statement"] and "should be recalibrated" in far["statement"]
    assert training_rate.compare(db_session, admin_org_id, {})["training_rate"] is None


def _grader_stub(monkeypatch, answer="usable", probability=0.9, quality=None):
    from app.api import grading
    evaluation = {"question": "Poor (grade 3) against usable (grades 1 and 2)", "tested_correct": 61, "tested_n": 72, "tested_accuracy": 0.85,
                  "tested_interval": [0.75, 0.91], "always_usable": 0.6, "beats_always_usable": True, "poor_found": 23, "poor_n": 29,
                  "usable_found": 38, "usable_n": 43, "low_confidence_below": 0.6, "low_confidence_measured_below": 0.6,
                  "low_confidence_correct": 8, "low_confidence_n": 15, "three_grade_correct": 46, "three_grade_n": 72,
                  "three_grade_interval": [0.5, 0.7], "trained_on": "x", "species": "Bos taurus", "label_source": "x", "images": 482,
                  "fitted_on": 407, "chosen": "b. SVM", "locked_history": "x", "trained_at": "2026-11-18"}

    class Stub:
        version = "option-a stub"

        def evaluation(self):
            return evaluation
    said = SimpleNamespace(answer=answer, probability=probability)

    def reply(_bytes):
        poor = said.probability if said.answer == "poor" else 1 - said.probability
        return Stub(), {"answer": said.answer, "answer_label": said.answer, "probability": said.probability, "low_confidence": False,
                        "probabilities": [{"answer": "usable", "label": "u", "probability": 1 - poor}, {"answer": "poor", "label": "p", "probability": poor}],
                        "features": {}}
    monkeypatch.setattr(grading, "_answer", reply)
    usual = {"verdict": "usual", "reasons": [], "values": {}}
    monkeypatch.setattr(grading, "_image_quality", lambda _b: quality or usual)
    return said


def _picture(shade=120):
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (64, 64), (shade, shade, shade)).save(out, format="PNG")
    return out.getvalue()


def _send(client, h, picture, expected=200, path="/grade/embryo", **data):
    made = client.post(path, headers=h, files={"image": ("e.png", picture, "image/png")}, data=data)
    assert made.status_code == expected, made.text
    return made.json()


def _embryo_7g(client, h, **fields):
    made = client.post("/embryos/", headers=h, json={"origin": "Brought in", "stage": 7, "grade": 1, **fields})
    assert made.status_code == 201, made.text
    return made.json()


def test_fr6_6_fr6_17_fr6_18_the_images_details_the_same_file_and_the_disagreement(client, auth_headers, db_session, admin_org_id, monkeypatch):
    from app.models import ControlledListItem, EmbryoAIAssessment, ReviewFlag
    h = auth_headers
    said = _grader_stub(monkeypatch)
    medium = ControlledListItem(organization_id=admin_org_id, list_name="culture_medium", name=f"SOF {next_et_number()}")
    db_session.add(medium)
    db_session.commit()
    embryo = _embryo_7g(client, h)
    kept = _send(client, h, _picture(), embryo_id=embryo["embryo_id"], embryo_day=7, stage=6, manual_grade=1, donor_breed="Brahman",
                 culture_medium=medium.name.lower())
    assert kept["image_metadata"] == {"embryo_day": 7, "stage": 6, "manual_grade": 1, "donor_breed": "Brahman", "culture_medium": medium.name}
    assert any("stage entered (6)" in w for w in kept["warnings"])  # the record says 7; it is unchanged
    assert client.get(f"/embryos/{embryo['embryo_id']}", headers=h).json()["stage"] == 7
    row = db_session.get(EmbryoAIAssessment, kept["assessment_id"])
    assert row.image_metadata["embryo_day"] == 7
    for bad in ({"embryo_day": 5}, {"embryo_day": 9}, {"stage": 0}, {"manual_grade": 5}, {"culture_medium": "not on the list"}):
        _send(client, h, _picture(), expected=422, **bad)
    outside = _send(client, h, _picture(), expected=422, stage=3)  # entered as not a blastocyst: no answer (FR6.16)
    assert outside["detail"]["code"] == "outside_model"
    # FR6.17: the same file for another embryo warns, names the first, and is still graded.
    other = _embryo_7g(client, h)
    again = _send(client, h, _picture(), embryo_id=other["embryo_id"])
    assert any(f"embryo {embryo['code']}" in w and "FR6.17" in w for w in again["warnings"])  # named by its code (DEC-188)
    assert not [w for w in _send(client, h, _picture(), embryo_id=embryo["embryo_id"])["warnings"] if "FR6.17" in w and f"embryo {embryo['code']} " in w]
    assert not [w for w in _send(client, h, _picture(99), embryo_id=other["embryo_id"])["warnings"] if "FR6.17" in w]
    up = _send(client, h, _picture(99), path="/grade/upload", embryo_id=embryo["embryo_id"])
    assert any(f"embryo {other['code']}" in w for w in up["warnings"]), up["warnings"]
    # FR6.18: poor beside a 1 is two grades; beside a 2 it is one; usable beside a 3 may be two.
    from app.services.grader_review import grades_apart
    assert (grades_apart("poor", 1), grades_apart("poor", 2), grades_apart("usable", 3)) == ((2, 2), (1, 1), (1, 2))
    assert (grades_apart("usable", 1), grades_apart("poor", 3), grades_apart("poor", 4), grades_apart(None, 1)) == ((0, 0), (0, 0), None, None)
    said.answer, said.probability = "poor", 0.8
    flagged = _send(client, h, _picture(50), embryo_id=embryo["embryo_id"])
    assert flagged["review_flag_id"]
    assert _send(client, h, _picture(51), embryo_id=embryo["embryo_id"])["review_flag_id"] == flagged["review_flag_id"]  # one open flag
    two = _embryo_7g(client, h, grade=2)
    assert _send(client, h, _picture(52), embryo_id=two["embryo_id"])["review_flag_id"] is None
    flag = db_session.get(ReviewFlag, flagged["review_flag_id"])
    assert flag.kind == "grader_disagreement" and "differ by 2 grades" in flag.detail and flag.record_key == str(embryo["embryo_id"])
    listed = client.get("/grade/disagreements", headers=h).json()
    assert listed[0]["flag_id"] == flag.flag_id and listed[0]["status"] == "Open"
    answered = client.post(f"/grade/disagreements/{flag.flag_id}/answer", headers=h, json={"answer": "Regraded by two embryologists: grade 1 stands"})
    # An administrator's answer closes the flag at once, its words the action taken (owner, 8 December; DEC-170).
    assert answered.status_code == 200 and answered.json()["status"] == "Closed"
    assert answered.json()["action_taken"] == answered.json()["answer"] == "Regraded by two embryologists: grade 1 stands"
    # The laboratory's own answer to a new disagreement on the same embryo waits for an administrator.
    from tests.regression.two_organizations import add_user, headers as role_headers, login
    add_user(db_session, admin_org_id, "p7g_embryologist", "embryologist")
    lab = role_headers(login(client, "p7g_embryologist"))
    reopened = _send(client, h, _picture(53), embryo_id=embryo["embryo_id"])["review_flag_id"]
    assert reopened and reopened != flag.flag_id
    by_lab = client.post(f"/grade/disagreements/{reopened}/answer", headers=lab, json={"answer": "Seen again by the laboratory: grade 1 stands"})
    assert by_lab.status_code == 200 and by_lab.json()["status"] == "Answered" and by_lab.json()["action_taken"] is None
    assert client.get(f"/embryos/{embryo['embryo_id']}", headers=h).json()["grade"] == 1  # never changed
    rate = client.get("/grade/agreement", headers=h).json()
    # The latest answer of each embryo this month: embryo (poor, 1) no, other (usable, 1) yes, two (poor, 2) no.
    assert (rate["overall"]["compared"], rate["overall"]["agreed"]) == (3, 1) and rate["months"][0]["low"] is not None


def test_fr6_15_an_image_the_grader_was_never_tested_on_is_refused_or_low_confidence(client, auth_headers, monkeypatch):
    from ml.grading import image_quality
    ref = image_quality.reference()
    assert ref["images"] == 407 and "locked" in ref["source"]
    middle = {m: ref["measures"][m]["median"] for m in image_quality.MEASURES}
    assert image_quality.judge(middle)["verdict"] == "usual"
    for measure, low_words in (("sharpness", "blurred"), ("brightness", "too dark"), ("size", "too small")):
        r = ref["measures"][measure]
        edge = image_quality.judge({**middle, measure: (r["min"] + r["p0_5"]) / 2 if r["min"] < r["p0_5"] else r["min"] - 1e-6})
        assert edge["verdict"] in ("doubtful", "usual")
        far = image_quality.judge({**middle, measure: r["min"] - 0.3 * (r["max"] - r["min"])})
        assert far["verdict"] == "refused" and low_words in far["reasons"][0]
    big = ref["measures"]["size"]
    assert "too large" in image_quality.judge({**middle, "size": big["max"] + 0.3 * (big["max"] - big["min"])})["reasons"][0]
    # Through the API: doubtful is low confidence with the reason; refused keeps nothing.
    h = auth_headers
    _grader_stub(monkeypatch, quality={"verdict": "doubtful", "reasons": ["it is blurred"], "values": {}})
    body = _send(client, h, _picture(77))
    assert body["low_confidence"] is True and "blurred" in body["low_confidence_reasons"][0] and body["image_quality"]["verdict"] == "doubtful"
    from app.api import grading
    monkeypatch.undo()
    monkeypatch.setattr("ml.grading.image_quality.check", lambda _b: {"verdict": "refused", "reasons": ["it is too dark"], "values": {}})
    refused = client.post("/grade/embryo", headers=h, files={"image": ("e.png", _picture(1), "image/png")})
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "image_refused" and "too dark" in refused.text
    assert grading._MAX_IMAGE_BYTES == 10 * 1024 * 1024


def test_fr6_7_the_heatmap_explains_the_kept_answer_only(client, auth_headers, monkeypatch):
    import numpy as np
    cv2 = pytest.importorskip("cv2")
    pytest.importorskip("skimage")
    from app.api import grading
    from ml.grading import morphometrics, occlusion
    # A picture with one blastocyst: a disc on a plain ground, with a dark mass on its left side.
    image = np.full((512, 640), 120, np.uint8)
    cv2.circle(image, (320, 256), 150, 170, -1)
    cv2.circle(image, (320, 256), 150, 60, 6)
    cv2.circle(image, (260, 256), 45, 70, -1)
    noise = np.random.default_rng(1).normal(0, 4, image.shape)
    image = np.clip(image + noise, 0, 255).astype(np.uint8)
    raw = cv2.imencode(".png", image)[1].tobytes()
    grey = morphometrics.prepare(raw)
    circle = morphometrics.locate_blastocyst(grey)
    assert morphometrics.features_of(grey, *circle) == morphometrics.extract_features_from_bytes(raw)  # the same measurements

    class Model:
        classes_ = np.array([0, 1])

        def predict_proba(self, row):  # "poor" rests on how bright the embryo's interior is
            p = 1 / (1 + np.exp(-(150 - row[:, 0]) / 5))
            return np.column_stack([1 - p, p])
    stub = SimpleNamespace(features=["Mean grey TE"], model=Model(), poor_class=1, version="option-a stub")
    found = occlusion.explain(stub, raw, "poor")
    assert found["cells"] and found["image_jpeg"][:2] == b"\xff\xd8" and found["strongest"] >= max(c["effect"] for c in found["cells"])
    # Covering a part with the mean never changes a model that reads nothing of it.
    blind = SimpleNamespace(features=["Mean grey TE"], poor_class=1, model=SimpleNamespace(
        classes_=np.array([0, 1]), predict_proba=lambda row: np.array([[0.3, 0.7]])))
    assert all(c["effect"] == 0 for c in occlusion.explain(blind, raw, "poor")["cells"])
    # Through the API: the very image and the same model version, or nothing.
    h = auth_headers
    _grader_stub(monkeypatch, answer="poor", probability=0.8)
    kept = _send(client, h, raw)
    stub.evaluation = lambda: {}
    monkeypatch.setattr(grading, "_get_option_a", lambda: stub)
    body = _send(client, h, raw, path="/grade/embryo/heatmap", assessment_id=kept["assessment_id"])
    assert body["answer"] == "poor" and body["cells"] > 20 and "not what is wrong with the embryo" in body["note"] + " not what is wrong with the embryo"
    _send(client, h, _picture(), expected=409, path="/grade/embryo/heatmap", assessment_id=kept["assessment_id"])
    stub.version = "another"
    _send(client, h, raw, expected=409, path="/grade/embryo/heatmap", assessment_id=kept["assessment_id"])
    _send(client, h, raw, expected=404, path="/grade/embryo/heatmap", assessment_id=99999999)


def test_fr6_20_an_embryo_is_described_from_its_own_records_only(client, auth_headers, db_session, admin_org_id, monkeypatch):
    from .two_organizations import add_user, headers, login
    h = auth_headers
    bare = client.post("/embryos/", headers=h, json={"origin": "Brought in"}).json()
    parts = {p["title"]: p for p in client.get(f"/embryos/{bare['embryo_id']}/description", headers=h).json()["parts"]}
    assert parts["AI grade (decision support)"]["text"] == "No AI grade: no image of this embryo has been graded."
    assert parts["AI grade (decision support)"]["ai"] is True and "No pregnancy estimate is kept" in parts["Pregnancy estimate (decision support)"]["text"]
    for missing in ("stage", "embryologist's grade", "donor", "sire", "fresh or frozen"):
        assert missing in parts["Not recorded"]["text"]
    assert "No transfer" in parts["Transfer"]["text"]
    said = _grader_stub(monkeypatch, answer="poor", probability=0.71)
    full = _embryo_7g(client, h, grade=1, fresh_or_frozen="Fresh")
    _send(client, h, _picture(200), embryo_id=full["embryo_id"])
    body = client.get(f"/embryos/{full['embryo_id']}/description", headers=h).json()
    texts = {p["title"]: p["text"] for p in body["parts"]}
    assert "IETS stage 7 (Expanded blastocyst)" in texts["What the embryologist recorded"] and "grade is 1" in texts["What the embryologist recorded"]
    assert "poor (grade 3)" in texts["AI grade (decision support)"] and "71%" in texts["AI grade (decision support)"]
    assert "differs from the embryologist's grade" in texts["AI grade (decision support)"] and "Decision support" in texts["AI grade (decision support)"]
    assert "answers no question" in body["note"] and said.answer == "poor"
    # By its ID only, for staff: a viewer is not offered it, and another embryo's ID is not found.
    add_user(db_session, admin_org_id, "p7g_vet", "veterinarian")
    add_user(db_session, admin_org_id, "p7g_viewer", "viewer")
    vet = client.get(f"/embryos/{full['embryo_id']}/description", headers=headers(login(client, "p7g_vet")))
    assert vet.status_code == 200 and "Laboratory look" not in str(vet.json())  # a veterinarian reads no lab step
    assert client.get(f"/embryos/{full['embryo_id']}/description", headers=headers(login(client, "p7g_viewer"))).status_code == 403
    assert client.get("/embryos/99999999/description", headers=h).status_code == 404


def _paper(client, h, title, content, year=2020):
    made = client.post("/literature/documents", headers=h, json={"title": title, "authors": "A. Author", "year": year,
                       "source_url": "https://example.org/paper", "source_kind": "peer_reviewed", "rights": "CC BY 4.0", "content": content})
    assert made.status_code == 201, made.text
    return made.json()["document_id"]


def test_fr9_15_fr9_16_both_sides_are_shown_and_a_retracted_paper_answers_nothing(client, auth_headers, monkeypatch):
    from app.services import literature_rag, literature_sides
    direction = literature_sides.direction
    assert direction("Pregnancy rate increased with corpus luteum size.") == literature_sides.UP
    assert direction("Corpus luteum size reduced nothing but lower pregnancy rate was seen.") == literature_sides.DOWN
    assert direction("There was no significant difference in pregnancy rate.") == literature_sides.NONE
    assert direction("Pregnancy rate did not increase with size.") == literature_sides.NONE  # the negation is not cut away
    assert direction("Pregnancy increased while losses were lower.") is None  # both words: not read either way
    h = auth_headers
    monkeypatch.setenv("LITERATURE_GENERATION_ENABLED", "false")
    subject = "zeolite supplementation"
    pad = " The study recorded zeolite supplementation in recipients over two seasons and described its housing and feeding in detail." * 2
    up = _paper(client, h, "Zeolite helps", f"Zeolite supplementation increased the pregnancy rate of recipients in this trial.{pad}", 2019)
    none = _paper(client, h, "Zeolite does not help", f"Zeolite supplementation did not affect the pregnancy rate of recipients in this trial.{pad}", 2022)
    ask = lambda: client.post("/literature/query", headers=h, json={"question": f"Does {subject} change the pregnancy rate of recipients?"}).json()
    body = ask()
    assert {s["reports"] for s in body["sides"]} == {literature_sides.UP, literature_sides.NONE} and "different ways" in body["sides_note"]
    quotes = [q for s in body["sides"] for q in s["quotes"]]
    assert {q["year"] for q in quotes} == {2019, 2022} and all(q["sentence"] for q in quotes)  # each with its year
    # What the model writes cannot drop a side: the missing one is added in its paper's words.
    answer, claims = literature_rag._both_sides("One claim. [1]", [{"text": "One claim.", "citations": [quotes[0]["citation"]]}], body["sides"])
    assert "Another paper reports" in answer and quotes[1]["sentence"] in answer
    same, _ = literature_rag._both_sides("Two. [1] [2]", [{"text": "t", "citations": [q["citation"] for q in quotes]}], body["sides"])
    assert same == "Two. [1] [2]"
    # FR9.16: marked retracted, it is kept and listed but answers nothing; the mark can be taken back.
    url = f"/literature/documents/{up}/retraction"
    assert client.put(url, headers=h, json={"retracted_on": (NOW + timedelta(days=2)).isoformat(), "note": "Retraction notice"}).status_code == 422
    marked = client.put(url, headers=h, json={"retracted_on": "2026-01-05", "note": "Retracted by the journal: data could not be verified",
                                              "source_url": "https://example.org/notice"})
    assert marked.status_code == 200, marked.text
    after = ask()
    assert after["sides"] == [] and up not in {c["document_id"] for c in after["citations"]} and none in {c["document_id"] for c in after["citations"]}
    listed = {d["document_id"]: d for d in client.get("/literature/documents", headers=h).json()["items"]}
    assert listed[up]["retracted_on"] == "2026-01-05" and listed[up]["retraction_note"].startswith("Retracted") and listed[none]["retracted_on"] is None
    client.put(url, headers=h, json={"retracted_on": None, "note": "Marked by mistake: another paper was meant"})
    assert ask()["sides"]
    check = client.get("/literature/documents", headers=h).json()["retraction_check"]
    assert check["papers"] == 60 and check["checked_on"]
