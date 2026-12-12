"""Regression: leads from the public page and numbered client codes (owner, 10 December 2026; migration 060, DEC-171).

The journey starts with a visitor: they leave their name, email, phone and farm (required), and may say where the farm
is, which animals they keep, the breed and the service they want and how many pregnancies. The administrator reads the
leads as a table, calls them, and makes a client from one (CL-n, with the farm registered as that client's) or deletes
it. Every client's code is the server's, CL-1, CL-2 ..., never typed and never empty.
"""
from app.models import Client, Laboratory, PublicInquiry
from app.services import client_codes

from .two_organizations import add_user, headers, login

LEAD = {"name": "Riaz Ahmed", "email": "riaz@example.org", "phone": "0300-7654321", "message": "We want ten Sahiwal pregnancies",
        "farm": "Riaz Dairy", "city": "Okara", "animals": "Recipients", "animal_count": 40, "breed": "Sahiwal",
        "service": "Embryo transfer", "pregnancies_wanted": 10}


def _lead(client, db_session, **change) -> PublicInquiry:
    assert client.post("/public/inquiries", json={**LEAD, **change}).status_code == 201
    return db_session.query(PublicInquiry).order_by(PublicInquiry.inquiry_id.desc()).first()


def test_a_lead_keeps_what_the_visitor_said_and_the_administrator_reads_it(client, auth_headers, db_session):
    row = _lead(client, db_session)
    assert (row.farm, row.city, row.animals, row.animal_count, row.breed, row.service, row.pregnancies_wanted) == (
        "Riaz Dairy", "Okara", "Recipients", 40, "Sahiwal", "Embryo transfer", 10)
    listed = client.get("/consultations/inquiries", headers=auth_headers).json()[0]
    assert {k: listed[k] for k in ("farm", "city", "animals", "breed", "service", "pregnancies_wanted", "client_id")} == {
        "farm": "Riaz Dairy", "city": "Okara", "animals": "Recipients", "breed": "Sahiwal", "service": "Embryo transfer",
        "pregnancies_wanted": 10, "client_id": None}


def test_only_name_email_phone_farm_and_the_message_are_required(client, db_session, admin_org_id):
    sent = client.post("/public/inquiries", json={k: LEAD[k] for k in ("name", "email", "phone", "message", "farm")})
    assert sent.status_code == 201, sent.text
    blank = client.post("/public/inquiries", json={**LEAD, "message": "Another question", "city": " ", "animals": "",
                                                    "service": "", "animal_count": "", "breed": ""})
    assert blank.status_code == 201, blank.text
    row = db_session.query(PublicInquiry).order_by(PublicInquiry.inquiry_id.desc()).first()
    assert (row.city, row.animals, row.service, row.animal_count, row.breed) == (None, None, None, None, None)
    assert client.post("/public/inquiries", json={k: LEAD[k] for k in ("name", "email", "phone", "message")}).status_code == 422


def test_the_administrator_makes_a_client_from_a_lead_with_its_farm(client, auth_headers, db_session, admin_org_id):
    row = _lead(client, db_session)
    vet = add_user(db_session, admin_org_id, "lead_vet", "veterinarian")
    body = {"name": "Riaz Dairy", "farm": "Riaz Dairy", "contact_name": "Riaz Ahmed", "contact_phone": "0300-7654321",
            "contact_email": "riaz@example.org", "notes": "From the public page"}
    assert client.post(f"/consultations/inquiries/{row.inquiry_id}/client", headers=headers(login(client, vet.username)),
                       json=body).status_code == 403
    assert client.post(f"/consultations/inquiries/{row.inquiry_id}/client", headers=auth_headers,
                       json={**body, "code": "CL-77"}).status_code == 422  # the code is the server's

    made = client.post(f"/consultations/inquiries/{row.inquiry_id}/client", headers=auth_headers, json=body)
    assert made.status_code == 201, made.text
    answer = made.json()
    assert client_codes.number_of(answer["code"]) is not None and answer["farm"] == "Riaz Dairy" and answer["farm_note"] is None
    db_session.expire_all()
    new = db_session.get(Client, answer["client_id"])
    assert (new.name, new.code, new.contact_phone) == ("Riaz Dairy", answer["code"], "0300-7654321")
    farm = db_session.query(Laboratory).filter_by(name="Riaz Dairy").one()
    assert (farm.client_id, farm.is_farm, farm.site_type, farm.city) == (new.client_id, True, "Farm", "Okara")
    lead = answer["lead"]
    assert (lead["status"], lead["client_id"], lead["client_code"]) == ("Client", new.client_id, new.code) and lead["handled_by"]
    again = client.post(f"/consultations/inquiries/{row.inquiry_id}/client", headers=auth_headers, json=body)
    assert again.status_code == 409 and new.code in again.text
    assert client.post("/consultations/inquiries/999999/client", headers=auth_headers, json=body).status_code == 404


def test_a_farm_already_registered_is_linked_or_left_with_the_reason(client, auth_headers, db_session, admin_org_id):
    owner = client.post("/clients/", headers=auth_headers, json={"name": "Old Owner"}).json()
    db_session.add_all([Laboratory(organization_id=admin_org_id, name="Free Farm", site_type="Farm", is_farm=True),
                        Laboratory(organization_id=admin_org_id, name="Owned Farm", site_type="Farm", is_farm=True,
                                   client_id=owner["client_id"])])
    db_session.commit()
    first = _lead(client, db_session, farm="free farm")
    linked = client.post(f"/consultations/inquiries/{first.inquiry_id}/client", headers=auth_headers,
                         json={"name": "Free Client", "farm": " free farm "}).json()
    assert linked["farm"] == "Free Farm" and linked["farm_note"] is None
    second = _lead(client, db_session, farm="Owned Farm", message="A second lead")
    # Its farm is another client's, so it may be that client (DEC-183): made a new one only once confirmed.
    left = client.post(f"/consultations/inquiries/{second.inquiry_id}/client", headers=auth_headers,
                       json={"name": "Second Client", "farm": "Owned Farm"}, params={"confirm_duplicate": "true"}).json()
    assert left["farm"] is None and "Old Owner" in left["farm_note"]
    db_session.expire_all()
    farms = {f.name: f.client_id for f in db_session.query(Laboratory).filter(Laboratory.name.in_(["Free Farm", "Owned Farm"]))}
    assert farms == {"Free Farm": linked["client_id"], "Owned Farm": owner["client_id"]}


def test_every_client_is_numbered_by_the_server_whatever_the_path(client, auth_headers, db_session, admin_org_id):
    first = client.post("/clients/", headers=auth_headers, json={"name": "First"}).json()["code"]
    n = client_codes.number_of(first)
    assert n is not None
    direct = Client(organization_id=admin_org_id, name="Saved directly")  # the importer's path: no code given
    db_session.add(direct)
    db_session.commit()
    assert direct.code == f"CL-{n + 1}"
    assert client.post("/clients/", headers=auth_headers, json={"name": "Third"}).json()["code"] == f"CL-{n + 2}"
    found = client.get("/clients/", headers=auth_headers, params={"search": f"CL-{n + 2}"}).json()["items"]
    assert [c["name"] for c in found] == ["Third"]


def test_a_dataset_client_keeps_its_own_id_and_is_found_by_it(client, auth_headers, db_session, admin_org_id):
    old = Client(organization_id=admin_org_id, name="AQ Cattle", source_code="CL-AQ")
    db_session.add(old)
    db_session.commit()
    assert client_codes.number_of(old.code) is not None and old.source_code == "CL-AQ"
    found = client.get("/clients/", headers=auth_headers, params={"search": "CL-AQ"}).json()["items"]
    assert [(c["name"], c["source_code"], c["code"]) for c in found] == [("AQ Cattle", "CL-AQ", old.code)]


def test_the_importer_finds_clients_by_the_datasets_id_not_the_code():
    from app.services.dataset_import import TABLES

    assert dict((name, match) for name, _model, match in TABLES)["clients"] == ("source_code",)
