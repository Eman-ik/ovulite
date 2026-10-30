"""Regression: screens showed transfer_id (the database key) as if it were the ET number.

For imported records the two differ (ET 278 is transfer_id 1209), so "#1209" pointed people at the wrong animal.
Responses that carry only transfer_id now carry et_number too, the list can be searched by it, and backend labels
use it.
"""
from datetime import date, timedelta

from app.models import ETTransfer, Recipient


def seed(db_session, organization_id):
    recipient = Recipient(organization_id=organization_id, tag_id="R-ET-1")
    db_session.add(recipient)
    db_session.flush()
    earlier = ETTransfer(organization_id=organization_id, et_number=277, et_date=date(2025, 11, 1),
                         recipient_id=recipient.recipient_id)
    # Pending first check (30-60 days ago, no result), so it is on the dashboard pipeline.
    target = ETTransfer(organization_id=organization_id, et_number=278, et_date=date.today() - timedelta(days=45),
                        recipient_id=recipient.recipient_id)
    db_session.add_all([earlier, target])
    db_session.flush()
    assert target.transfer_id != 278  # the case that was broken
    return earlier, target


def test_list_can_be_searched_by_et_number(client, auth_headers, admin_org_id, db_session):
    _, target = seed(db_session, admin_org_id)
    response = client.get("/transfers/", params={"et_number": 278}, headers=auth_headers)
    assert response.status_code == 200, response.text
    assert [(i["transfer_id"], i["et_number"]) for i in response.json()["items"]] == [(target.transfer_id, 278)]
    assert client.get("/transfers/", params={"et_number": 999}, headers=auth_headers).json()["total"] == 0


def test_id_only_responses_carry_the_et_number(client, auth_headers, admin_org_id, db_session):
    earlier, target = seed(db_session, admin_org_id)
    case = client.get(f"/cases/{target.transfer_id}", headers=auth_headers)
    assert case.status_code == 200, case.text
    assert case.json()["et_number"] == 278
    chain = client.get(f"/vet/transfers/{target.transfer_id}/outcome-chain", headers=auth_headers)
    assert chain.status_code == 200, chain.text
    assert chain.json()["et_number"] == 278
    timeline = client.get(f"/case-timeline/{target.transfer_id}/timeline", headers=auth_headers)
    assert timeline.status_code == 200, timeline.text
    history = timeline.json()["recipient_history"]["items"]
    assert [(h["transfer_id"], h["et_number"]) for h in history] == [(earlier.transfer_id, 277)]


def test_dashboard_pipeline_labels_use_the_et_number(client, auth_headers, admin_org_id, db_session):
    _, target = seed(db_session, admin_org_id)
    response = client.get("/dashboard/pipeline", params={"page_size": 50}, headers=auth_headers)
    assert response.status_code == 200, response.text
    rows = [r for r in response.json()["items"] if r["entity_id"] == target.transfer_id]
    assert rows and all(r["label"] == "ET 278" for r in rows)
