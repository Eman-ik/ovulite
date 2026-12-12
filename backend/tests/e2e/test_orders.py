"""Client orders on the imported records, checked live (SRS FR2.53 to FR2.58, §3.12.9; DEC-107 step 6, DEC-108).

The QA copy holds the 20 imported orders, their 379 lines and the 13 transfers the order sheets name. None of the
orders records what counts as a delivered pregnancy, so none may claim a delivered count. The last check writes an
order of its own into the QA copy.
"""
import datetime as dt

import pytest

from tests.e2e.helpers import unique
from tests.et_numbers import next_et_number

pytestmark = pytest.mark.e2e


def _all_orders(client, h):
    response = client.get("/orders/", headers=h, params={"page_size": 100})
    assert response.status_code == 200, response.text
    return response.json()


def test_fr2_56_the_imported_orders_count_their_linked_transfers_and_claim_no_delivered_figure(client, headers):
    orders = _all_orders(client, headers["admin"])
    imported = [o for o in orders["items"] if o["source_reference"]]
    assert len(imported) == 20
    assert sum(o["progress"]["linked"] for o in imported) == 13  # the transfers the sheets name
    # No imported order records its definition of a delivered pregnancy: nothing is assumed for it.
    assert all(o["progress"]["delivered"] is None and o["progress"]["definition_missing"] for o in imported)
    assert any(o["terms_recorded"] for o in imported)


def test_fr2_58_terms_for_administrators_only_and_nothing_for_outsiders(client, headers):
    for role in ("embryologist", "veterinarian"):
        assert all(o["terms_recorded"] is None for o in _all_orders(client, headers[role])["items"]), role
    for role in ("viewer", "researcher"):
        assert client.get("/orders/", headers=headers[role]).status_code == 403
    assert client.post("/orders/", headers=headers["veterinarian"], json={"client_id": 1}).status_code == 403


def test_fr10_14_a_client_report_from_the_imported_records(client, headers):
    hamza = next(o for o in _all_orders(client, headers["admin"])["items"] if o["code"] == "ORD-HAMZA")
    report = client.get(f"/reports/client/{hamza['client_id']}", headers=headers["admin"], params={"format": "csv"})
    assert report.status_code == 200, report.text
    lines = report.text.splitlines()
    rows = [line for line in lines if not line.startswith("#")][1:]
    stated = next(line for line in lines if line.startswith("# Rows: "))
    assert stated.startswith(f"# Rows: {len(rows)} ") and len(rows) >= hamza["progress"]["linked"]
    assert any(line.startswith("# Progress: ORD-HAMZA (Completed): ordered 4; delivered not counted") for line in lines)
    pdf = client.get(f"/reports/order/{hamza['order_id']}", headers=headers["admin"])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get(f"/reports/client/{hamza['client_id']}", headers=headers["veterinarian"]).status_code == 403


def test_fr2_53_to_2_55_an_order_is_recorded_a_transfer_linked_and_progress_follows(client, headers):
    admin = headers["admin"]
    farm = client.post("/clients/", headers=admin, json={"name": unique("QA Order Farm")})
    assert farm.status_code == 201, farm.text
    order = client.post("/orders/", headers=admin, json={
        "client_id": farm.json()["client_id"], "pregnancies_ordered": 1, "delivered_basis": "Days after",
        "delivered_min_days": 83, "terms_recorded": "1 pregnancy of 3 months"}).json()
    assert order["status"] == "New"
    line = client.post(f"/orders/{order['order_id']}/lines", headers=admin, json={"purpose": "Embryo transfer"}).json()
    assert line["status"] == "In progress"
    recipient = client.post("/recipients/", headers=headers["veterinarian"],
                            json={"tag_id": f"QA-ORD-{next_et_number()}"}).json()["recipient_id"]
    transfer = client.post("/transfers/", headers=headers["veterinarian"], json={
        "et_number": next_et_number(), "et_date": str(dt.date.today()), "recipient_id": recipient}).json()
    linked = client.post(f"/orders/lines/{line['lines'][0]['line_id']}/transfers", headers=admin,
                         json={"transfer_id": transfer["transfer_id"]})
    assert linked.status_code == 200, linked.text
    p = linked.json()["progress"]
    assert (p["linked"], p["awaiting"], p["delivered"], p["still_to_deliver"]) == (1, 1, 0, 1)

    # It serves one line only (FR2.55), and the order is not complete with nothing delivered (§3.12.9).
    other = client.post("/orders/", headers=admin, json={"client_id": farm.json()["client_id"],
                                                         "pregnancies_ordered": 1}).json()
    other_line = client.post(f"/orders/{other['order_id']}/lines", headers=admin, json={}).json()["lines"][0]
    again = client.post(f"/orders/lines/{other_line['line_id']}/transfers", headers=admin,
                        json={"transfer_id": transfer["transfer_id"]})
    assert again.status_code == 409 and "one line only" in again.json()["detail"]
    done = client.put(f"/orders/{order['order_id']}", headers=admin, params={"version": linked.json()["version"]},
                      json={"status": "Completed"})
    assert done.status_code == 409 and "0 delivered of 1" in done.json()["detail"]
