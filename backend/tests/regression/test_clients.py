"""Regression: clients and the farms they own (schema proposal change 4, migration 023, PLAN step 3.2, DEC-94).

There was no client table: the register's 35 clients lived as text in case metadata, and the Clients page grouped
transfers by the *customer* column, a different field with 3 values. Clients are now records; a transfer and a farm
link to one. Contact details are personal data: only administrators read them.
"""
from app.models import Client
from tests.et_numbers import next_et_number

from .two_organizations import add_organization, add_user, headers, login


def _client(client, h, **fields):
    return client.post("/clients/", headers=h, json={"name": "Client A", **fields})


def test_an_administrator_keeps_clients_and_only_they_see_contacts(client, auth_headers, db_session, admin_org_id):
    created = _client(client, auth_headers, contact_phone="0300-0000000", notes="As recorded")
    assert created.status_code == 201, created.text
    client_id, code = created.json()["client_id"], created.json()["code"]
    assert created.json()["contact_phone"] == "0300-0000000"
    add_user(db_session, admin_org_id, "clients_vet", "veterinarian")
    research = headers(login(client, "clients_vet"))
    seen = client.get(f"/clients/{client_id}", headers=research)
    assert seen.status_code == 200 and seen.json()["name"] == "Client A" and seen.json()["contact_phone"] is None
    listed = client.get("/clients/", headers=research, params={"search": code}).json()["items"]
    assert [c["contact_phone"] for c in listed] == [None]
    assert _client(client, research).status_code == 403
    assert client.put(f"/clients/{client_id}", headers=research, json={"name": "Renamed"}).status_code == 403


def test_names_are_not_unique_but_codes_are(client, auth_headers):
    """Clients that may be another client stay separate rows until the review answers say otherwise (PLAN 5.4). Each takes
    the next code CL-n from the server; no request writes a code (DEC-171)."""
    first = _client(client, auth_headers, name="Ahmad").json()
    second = _client(client, auth_headers, name="Ahmad").json()
    n = int(first["code"].removeprefix("CL-"))
    assert second["code"] == f"CL-{n + 1}"
    assert _client(client, auth_headers, code="CL-ONE").status_code == 422
    assert client.put(f"/clients/{first['client_id']}", headers=auth_headers, json={"code": "CL-9"}).status_code == 422
    for body in ({"name": "  "}, {"name": "x", "bogus": 1}):
        assert client.post("/clients/", headers=auth_headers, json=body).status_code == 422


def test_a_transfer_names_its_client(client, auth_headers):
    client_id = _client(client, auth_headers, name="Farm Owner").json()["client_id"]
    recipient = client.post("/recipients/", headers=auth_headers, json={"tag_id": f"CLIENT-{next_et_number()}"}).json()
    transfer = client.post("/transfers/", headers=auth_headers, json={
        "et_number": next_et_number(), "et_date": "2026-03-01", "recipient_id": recipient["recipient_id"],
        "client_id": client_id, "customer_id": "DZF"})
    assert transfer.status_code == 201, transfer.text
    body = client.get(f"/transfers/{transfer.json()['transfer_id']}", headers=auth_headers).json()
    assert (body["client_id"], body["client_name"], body["customer_id"]) == (client_id, "Farm Owner", "DZF")
    assert client.get(f"/clients/{client_id}", headers=auth_headers).json()["transfers"] == 1


def test_another_organizations_client_is_refused(client, auth_headers, db_session):
    other = add_organization(db_session, "clients-elsewhere")
    foreign = Client(organization_id=other.organization_id, name="Elsewhere")
    db_session.add(foreign)
    db_session.flush()
    assert client.get(f"/clients/{foreign.client_id}", headers=auth_headers).status_code == 404
    assert client.put(f"/clients/{foreign.client_id}", headers=auth_headers, json={"name": "x"}).status_code == 404
    recipient = client.post("/recipients/", headers=auth_headers, json={"tag_id": f"CLIENT-{next_et_number()}"}).json()
    refused = client.post("/transfers/", headers=auth_headers, json={
        "et_number": next_et_number(), "et_date": "2026-03-01", "recipient_id": recipient["recipient_id"],
        "client_id": foreign.client_id})
    assert refused.status_code == 422 and "client_id" in refused.text
    for instance in list(db_session.new):
        if instance in db_session:
            db_session.expunge(instance)
