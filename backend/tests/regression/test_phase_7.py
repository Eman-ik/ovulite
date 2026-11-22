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
