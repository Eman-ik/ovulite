"""Regression: one stored transfer that broke the input rules made GET /transfers/ return 500.

Responses were validated with the create rules. A record loaded before those rules existed (first check dated
before the transfer, second result 'Calved', BCS 7) failed that validation, and FastAPI turned the failure into a
500 for the whole page, hiding every other record on it.
"""
from datetime import date
from decimal import Decimal

from app.models import ETTransfer
from tests.et_numbers import next_et_number


def insert(db_session, organization_id, **values):
    transfer = ETTransfer(organization_id=organization_id, et_date=date(2025, 6, 1), **values)
    db_session.add(transfer)
    db_session.flush()
    return transfer


def stored_rows(db_session, organization_id):
    return {
        9001: insert(db_session, organization_id, et_number=9001, pc1_date=date(2025, 7, 1), pc1_result="Pregnant"),
        9002: insert(db_session, organization_id, et_number=9002, pc1_date=date(2025, 5, 1), pc1_result="Open"),
        9003: insert(db_session, organization_id, et_number=9003, pc2_date=date(2026, 3, 1), pc2_result="Calved"),
        9004: insert(db_session, organization_id, et_number=9004, bc_score=Decimal("7"), cl_side="LCL",
                     cl_measure_mm=Decimal("80")),
    }


def test_list_returns_every_row_and_names_the_broken_rules(client, auth_headers, admin_org_id, db_session):
    stored_rows(db_session, admin_org_id)
    response = client.get("/transfers/", params={"page_size": 100}, headers=auth_headers)
    assert response.status_code == 200, response.text
    items = {item["et_number"]: item for item in response.json()["items"]}
    assert {9001, 9002, 9003, 9004} <= set(items)
    assert items[9001]["data_issues"] == []
    issues = items[9002]["data_issues"]  # SRS FR4.13: named with its dates
    assert len(issues) == 1 and issues[0].startswith("First pregnancy check (") and "cannot precede transfer (" in issues[0]
    # Shown as stored, not rewritten or dropped.
    assert items[9003]["pc2_result"] == "Calved"
    assert items[9003]["data_issues"] == ["Second pregnancy result must be Pregnant, Open or Recheck"]
    assert Decimal(str(items[9004]["bc_score"])) == 7
    assert len(items[9004]["data_issues"]) == 3


def test_detail_returns_a_row_that_breaks_the_rules(client, auth_headers, admin_org_id, db_session):
    rows = stored_rows(db_session, admin_org_id)
    response = client.get(f"/transfers/{rows[9003].transfer_id}", headers=auth_headers)
    assert response.status_code == 200, response.text
    assert response.json()["pc2_result"] == "Calved"
    assert response.json()["data_issues"]


def test_new_records_must_still_follow_the_rules(client, auth_headers):
    # Each body is a valid new transfer except for the one value under test, so each 422 is that rule's.
    def body(**fields):
        rec = client.post("/recipients/", json={"tag_id": f"RULE-{next_et_number()}"}, headers=auth_headers)
        return {"et_number": next_et_number(), "et_date": "2025-06-01", "recipient_id": rec.json()["recipient_id"],
                **fields}

    assert client.post("/transfers/", json=body(), headers=auth_headers).status_code == 201
    early = client.post("/transfers/", json=body(pc1_date="2025-05-01", pc1_result="Open"), headers=auth_headers)
    assert early.status_code == 422 and "cannot precede transfer" in early.text, early.text
    calved = client.post("/transfers/", json=body(pc2_date="2026-03-01", pc2_result="Calved"), headers=auth_headers)
    assert calved.status_code == 422 and "Second pregnancy result" in calved.text, calved.text
    bcs = client.post("/transfers/", json=body(bc_score=7), headers=auth_headers)
    assert bcs.status_code == 422 and "bc_score" in bcs.text, bcs.text
