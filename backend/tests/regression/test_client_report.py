"""Regression: the client report, PDF and CSV, from the records (SRS FR10.14; demo critical path step 8, DEC-107).

Nothing produced a report for a client: the order sheets were the only account a client got. Now an administrator
produces one for a client or an order, holding that client's records only, with the order's progress, the client's
frozen embryos, an "as of" time and the definitions.
"""
import base64
import csv
import io
import re
import zlib
from datetime import date, timedelta

from app.models import ETTransfer
from app.models.calving_record import CalvingRecord
from app.models.client import Client
from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.insemination import InseminationCheck, InseminationCycle

from ..et_numbers import next_et_number
from .two_organizations import add_organization, add_user, headers, login


def _records(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO("\n".join(line for line in text.splitlines() if not line.startswith("#")))))


def _pdf_text(data: bytes) -> str:
    """The text drawn on the pages: each content stream decoded (ASCII85 then Flate, as ReportLab writes them)."""
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        chunk = m.group(1).strip()
        for decode in (lambda b: zlib.decompress(base64.a85decode(b.strip(), adobe=True)), zlib.decompress):
            try:
                out.append(decode(chunk).decode("latin-1"))
                break
            except Exception:  # noqa: BLE001 - not this encoding; try the next
                continue
    return "\n".join(out)


def _setup(db_session, org_id):
    """Client A with an order and records; client B with its own, which A's report must not show."""
    farm_a, farm_b = Client(name="Report Farm A", organization_id=org_id), Client(name="Report Farm B", organization_id=org_id)
    db_session.add_all([farm_a, farm_b])
    db_session.flush()
    order = ClientOrder(organization_id=org_id, client_id=farm_a.client_id, code="ORD-RPT", status="In progress",
                        pregnancies_ordered=2, delivered_basis="First check")
    db_session.add(order)
    db_session.flush()
    line = ClientOrderLine(organization_id=org_id, order_id=order.order_id, line_number=1, purpose="Embryo transfer")
    db_session.add(line)
    db_session.flush()

    def transfer(**fields):
        t = ETTransfer(organization_id=org_id, et_number=next_et_number(), et_date=date(2025, 3, 1), **fields)
        db_session.add(t)
        db_session.flush()
        return t

    own = transfer(client_id=farm_a.client_id, farm_location="=HYPERLINK(\"x\")", pc1_date=date(2025, 4, 2),
                   pc1_result="Pregnant", pc2_date=date(2025, 5, 20), pc2_result="Non Pregnant")
    db_session.add(CalvingRecord(organization_id=org_id, transfer_id=own.transfer_id, outcome="Abortion",
                                 calving_date=None, date_basis="not_recorded", recorded_as="Abort 90 days"))
    serving = transfer(order_line_id=line.line_id, pc1_date=date(2025, 4, 1), pc1_result="Pregnant")  # no client
    other = transfer(client_id=farm_b.client_id, pc1_result="Pregnant")
    cycle = InseminationCycle(organization_id=org_id, animal_tag="RPT-COW", client_id=farm_a.client_id, code="AI-RPT",
                              decision="Inseminated", insemination_date=date(2025, 2, 1))
    db_session.add(cycle)
    db_session.flush()
    db_session.add(InseminationCheck(organization_id=org_id, cycle_id=cycle.cycle_id, check_date=date(2025, 3, 5),
                                     result="Open"))
    kept = Embryo(organization_id=org_id, status="Frozen", fresh_or_frozen="Frozen", owner_client_id=farm_a.client_id,
                  freezing_date=date(2024, 6, 1), storage_end_date=date.today() - timedelta(days=3))
    theirs = Embryo(organization_id=org_id, status="Frozen", fresh_or_frozen="Frozen", owner_client_id=farm_b.client_id)
    db_session.add_all([kept, theirs])
    db_session.flush()
    return {"a": farm_a, "b": farm_b, "order": order, "own": own, "serving": serving, "other": other, "kept": kept,
            "theirs": theirs}


def test_fr10_14_a_clients_report_holds_its_records_only_with_progress_embryos_and_definitions(
        client, auth_headers, db_session, admin_org_id):
    s = _setup(db_session, admin_org_id)
    response = client.get(f"/reports/client/{s['a'].client_id}?format=csv", headers=auth_headers)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert "report-farm-a" in response.headers["content-disposition"]
    text = response.text
    rows = _records(text)
    refs = {r["reference"] for r in rows}
    # Its own transfer, the transfer serving its order, its insemination; never the other client's.
    assert refs == {f"ET {s['own'].et_number}", f"ET {s['serving'].et_number}", "AI-RPT"}
    own = next(r for r in rows if r["reference"] == f"ET {s['own'].et_number}")
    assert (own["first_check"], own["second_check"]) == ("2025-04-02: Pregnant", "2025-05-20: Open (not pregnant)")
    assert own["loss_or_calving"] == 'Pregnancy lost (abortion), date not recorded (written "Abort 90 days")'
    assert own["farm"] == "'=HYPERLINK(\"x\")"  # a formula is written as text (FR10.11)
    assert next(r for r in rows if r["reference"] == "AI-RPT")["first_check"] == "2025-03-05: Open (not pregnant)"
    head = [line for line in text.splitlines() if line.startswith("# ")]
    assert any(line.startswith("# As of ") for line in head)
    assert any("Progress: ORD-RPT (In progress): ordered 2; delivered 1;" in line for line in head)
    assert any("Counts as delivered for ORD-RPT: Pregnant at the first check" in line for line in head)
    assert any(f"Embryo in storage: Embryo {s['kept'].embryo_id};" in line and "(past)" in line for line in head)
    assert not any(f"Embryo {s['theirs'].embryo_id};" in line for line in head)
    assert any(line.startswith("# Definition: Confirmed (delivered):") for line in head)


def test_fr10_14_an_orders_report_as_pdf_and_who_may_produce_one(client, auth_headers, db_session, admin_org_id):
    s = _setup(db_session, admin_org_id)
    pdf = client.get(f"/reports/order/{s['order'].order_id}", headers=auth_headers)
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF") and "ord-rpt" in pdf.headers["content-disposition"]
    drawn = _pdf_text(pdf.content)
    assert "Client report: Order ORD-RPT of Report Farm A" in drawn
    assert f"ET {s['serving'].et_number}" in drawn and f"ET {s['own'].et_number}" not in drawn  # the order's records only
    assert "Pregnant at the first check" in drawn and "Definitions" in drawn
    # The app's button asks for it as JSON: a download manager takes a PDF answer away from the page (IDM, step 8).
    wrapped = client.get(f"/reports/order/{s['order'].order_id}?delivery=json", headers=auth_headers).json()
    assert (wrapped["media_type"], wrapped["filename"].endswith(".pdf")) == ("application/pdf", True)
    assert base64.b64decode(wrapped["content_base64"]).startswith(b"%PDF")

    # The same order with no definition counts nothing as delivered, and says so.
    s["order"].delivered_basis = None
    db_session.flush()
    csv_text = client.get(f"/reports/order/{s['order'].order_id}?format=csv", headers=auth_headers).text
    assert ("delivered not counted (the order records no definition of a delivered pregnancy); pregnant but not "
            "counted as delivered 1;") in csv_text

    add_user(db_session, admin_org_id, "report_vet", "veterinarian")
    add_user(db_session, admin_org_id, "report_viewer", "viewer")
    for username in ("report_vet", "report_viewer"):
        refused = client.get(f"/reports/client/{s['a'].client_id}", headers=headers(login(client, username)))
        assert refused.status_code == 403, username
    other_org = add_organization(db_session, "report-elsewhere")
    stranger = Client(name="Elsewhere Farm", organization_id=other_org.organization_id)
    db_session.add(stranger)
    db_session.flush()
    assert client.get(f"/reports/client/{stranger.client_id}", headers=auth_headers).status_code == 404
    assert client.get("/reports/order/999999", headers=auth_headers).status_code == 404
