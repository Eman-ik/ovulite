"""Regression: a visitor's lead has a life (owner, 12 December 2026; DEC-183, P1 phase 3).

* A lead is New until an administrator sets it Contacted, or Declined with its reason; Make client makes it Client,
  which stays. Only New leads wait on the administrators' home and bell; the audit trail keeps each change.
* A lead that may be someone already known says so: the clients and other leads with the same phone (its last ten
  digits), email or farm. Make client asks to be confirmed when the lead may already be a client.
"""
from app.models import AuditEvent, Client, PublicInquiry

LEAD = {"name": "Nadia Bibi", "email": "Nadia@Example.org", "phone": "+92 300 1112223", "message": "Ten pregnancies, please",
        "farm": "Nadia Dairy", "service": "Embryo transfer", "pregnancies_wanted": 10}
BODY = {"name": "Nadia Dairy", "farm": "Nadia Dairy", "contact_name": "Nadia Bibi"}


def _lead(client, db_session, **change):
    assert client.post("/public/inquiries", json={**LEAD, **change}).status_code == 201
    return db_session.query(PublicInquiry).order_by(PublicInquiry.inquiry_id.desc()).first()


def _waiting(client, h):
    return next(i for i in client.get("/dashboard/home", headers=h).json()["items"] if i["key"] == "messages_waiting")["value"]


def _set(client, h, lead_id, expected=200, **body):
    answer = client.patch(f"/consultations/inquiries/{lead_id}", headers=h, json=body)
    assert answer.status_code == expected, answer.text
    return answer.json()


def test_a_lead_is_new_contacted_declined_or_a_client(client, auth_headers, db_session):
    h = auth_headers
    row = _lead(client, db_session)
    assert row.status == "New" and _waiting(client, h) == 1

    contacted = _set(client, h, row.inquiry_id, status="Contacted")
    assert contacted["status"] == "Contacted" and contacted["handled_by"] and _waiting(client, h) == 0
    assert "reason" in _set(client, h, row.inquiry_id, 422, status="Declined")["detail"]
    assert "only when the lead is declined" in _set(client, h, row.inquiry_id, 422, status="Contacted",
                                                    decline_reason="Too far")["detail"]
    _set(client, h, row.inquiry_id, 422, status="Client")  # set only by Make client
    declined = _set(client, h, row.inquiry_id, status="Declined", decline_reason="The farm is outside our area")
    assert (declined["status"], declined["decline_reason"]) == ("Declined", "The farm is outside our area")
    refused = client.post(f"/consultations/inquiries/{row.inquiry_id}/client", headers=h, json=BODY)
    assert refused.status_code == 409 and "declined" in refused.text

    # A screen that showed an older state is refused: it would undo another administrator's change.
    assert "someone changed it" in _set(client, h, row.inquiry_id, 409, status="Contacted", from_status="New")["detail"]
    again = _set(client, h, row.inquiry_id, status="Contacted", from_status="Declined")
    assert again["decline_reason"] is None
    made = client.post(f"/consultations/inquiries/{row.inquiry_id}/client", headers=h, json=BODY)
    assert made.status_code == 201, made.text
    assert made.json()["lead"]["status"] == "Client"
    assert "stays Client" in _set(client, h, row.inquiry_id, 409, status="New")["detail"]
    assert db_session.query(AuditEvent).filter_by(target_type="public_inquiry",
                                                  target_id=str(row.inquiry_id)).count() >= 5  # each change kept


def test_a_lead_that_may_be_known_says_so_and_make_client_asks(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    known = Client(organization_id=admin_org_id, name="Older Dairy", contact_phone="0300-1112223")
    db_session.add(known)
    db_session.commit()
    first = _lead(client, db_session)
    second = _lead(client, db_session, name="Nadia B.", phone="0321 9998887", email="nadia@example.org", farm="Other Farm",
                   message="Writing again")
    third = _lead(client, db_session, name="Someone Else", phone="0333 4445556", email="else@example.org", farm="Far Farm",
                  message="A new question")

    listed = {q["inquiry_id"]: q for q in client.get("/consultations/inquiries", headers=h).json()}
    db_session.refresh(known)
    assert f"Client {known.code} (same phone)" in listed[first.inquiry_id]["same_as"]
    assert listed[first.inquiry_id]["may_be_client"]
    assert any(s.startswith("Message from Nadia B.") and s.endswith("(same email)") for s in listed[first.inquiry_id]["same_as"])
    assert not listed[second.inquiry_id]["may_be_client"]  # the same email as a lead, not a client
    assert listed[third.inquiry_id]["same_as"] == [] and not listed[third.inquiry_id]["may_be_client"]

    asked = client.post(f"/consultations/inquiries/{first.inquiry_id}/client", headers=h, json=BODY)
    assert asked.status_code == 409 and asked.json()["detail"]["code"] == "possible_duplicate"
    assert known.code in asked.json()["detail"]["message"]
    made = client.post(f"/consultations/inquiries/{first.inquiry_id}/client", headers=h, json=BODY,
                       params={"confirm_duplicate": "true"})
    assert made.status_code == 201, made.text
    assert client.post(f"/consultations/inquiries/{third.inquiry_id}/client", headers=h,
                       json={**BODY, "name": "Far Farm", "farm": "Far Farm"}).status_code == 201
