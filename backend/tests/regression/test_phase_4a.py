"""Phase 4a: accounts and data entry (SRS FR1.11, FR1.14, FR1.18, FR2.1, FR2.7, FR2.8, FR2.12, FR2.16; migration 045).

Before: an email could be used twice in another letter case; "active": null deactivated an account past the guard on
the last administrator; an approval or refusal kept no note; a donor had no farm (the importer wrote it into the tag);
the case search read only the customer and farm text, with no earlier tags, donor, sire, identifier or client; farm,
client and dates were not filters; culture media and semen suppliers were free text; heat observed was Yes or No.
"""
from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.user import User
from tests.et_numbers import next_et_number

from .two_organizations import PASSWORD, add_user, headers, login

TODAY = date.today()


def _day(n):
    return (TODAY - timedelta(days=n)).isoformat()


# ── FR1.11 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_fr1_11_an_email_is_used_once_whatever_its_letter_case(client, auth_headers, db_session, admin_org_id):
    first = client.post("/admin/users", headers=auth_headers, json={
        "username": "fr111_a", "password": PASSWORD, "role": "embryologist", "email": "Lab.Lead@Example.org"})
    assert first.status_code == 201, first.text
    again = client.post("/admin/users", headers=auth_headers, json={
        "username": "fr111_b", "password": PASSWORD, "role": "embryologist", "email": "lab.lead@EXAMPLE.org"})
    assert again.status_code == 409 and "FR1.11" in again.json()["detail"]
    signed_up = client.post("/auth/register", json={"username": "fr111_c", "password": PASSWORD,
                                                    "email": "LAB.LEAD@example.org", "full_name": "C",
                                                    "signup_reason": "A prospective client"})
    assert signed_up.status_code == 409
    other = client.post("/admin/users", headers=auth_headers, json={
        "username": "fr111_d", "password": PASSWORD, "role": "embryologist", "email": "other@example.org"}).json()
    moved = client.put(f"/admin/users/{other['user_id']}", headers=auth_headers, json={"email": "Lab.lead@example.ORG"})
    assert moved.status_code == 409
    same = client.put(f"/admin/users/{first.json()['user_id']}", headers=auth_headers, json={"email": "lab.lead@example.org"})
    assert same.status_code == 200  # its own address, in another case, is not a clash
    db_session.add(User(username="fr111_e", password_hash="x", role="viewer", email="LAB.LEAD@example.org",
                        organization_id=admin_org_id))
    with pytest.raises(IntegrityError):  # the database holds it too
        db_session.flush()
    db_session.rollback()


# ── FR1.14 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_fr1_14_an_empty_active_or_role_never_deactivates_an_account(client, auth_headers, db_session):
    # Refused twice over: by the route's own guard, and by the new-account rules every edit is checked against
    # (`checked_changes`); switching either off alone still refuses it.
    me = client.get("/auth/me", headers=auth_headers).json()
    for body in ({"active": None}, {"role": None}):
        refused = client.put(f"/admin/users/{me['user_id']}", headers=auth_headers, json=body)
        assert refused.status_code == 422, (body, refused.text)
    assert client.get("/auth/me", headers=auth_headers).status_code == 200  # still active, still an administrator
    assert client.put(f"/admin/users/{me['user_id']}", headers=auth_headers, json={"full_name": "Admin"}).status_code == 200
    assert client.put(f"/admin/users/{me['user_id']}", headers=auth_headers, json={"active": False}).status_code in (400, 409)


# ── FR1.18 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def _sign_up(client, name):
    return client.post("/auth/register", json={"username": name, "password": PASSWORD, "email": f"{name}@example.org",
                                               "full_name": name, "signup_reason": "A prospective client"}).json()


def test_fr1_18_an_approval_or_refusal_keeps_its_note(client, auth_headers):
    yes, no = _sign_up(client, "fr118_yes"), _sign_up(client, "fr118_no")
    assert client.post(f"/admin/users/{yes['user_id']}/approve", headers=auth_headers,
                       json={"note": "Known client of Farm A"}).status_code == 200
    assert client.post(f"/admin/users/{no['user_id']}/reject", headers=auth_headers,
                       json={"note": "Not a farm we serve"}).status_code == 204
    listed = {u["username"]: u for u in client.get("/admin/users", headers=auth_headers,
                                                   params={"search": "fr118_", "page_size": 100}).json()["items"]}
    assert listed["fr118_yes"]["approval_note"] == "Known client of Farm A"
    assert listed["fr118_no"]["approval_note"] == "Not a farm we serve" and listed["fr118_no"]["approval_status"] == "rejected"
    # The count waiting comes from the server, whatever the page or a search shows.
    waiting = _sign_up(client, "fr118_wait")
    pending = client.get("/admin/users", headers=auth_headers, params={"approval_status": "pending", "page_size": 1}).json()
    assert pending["total"] >= 1 and all(u["approval_status"] == "pending" for u in pending["items"])
    names = {u["username"] for u in client.get("/admin/users", headers=auth_headers,
                                                params={"approval_status": "pending", "page_size": 100}).json()["items"]}
    assert "fr118_wait" in names and "fr118_yes" not in names and "fr118_no" not in names
    refused = client.get("/admin/users", headers=auth_headers, params={"approval_status": "rejected", "page_size": 100}).json()
    assert "fr118_no" in {u["username"] for u in refused["items"]}
    assert waiting["user_id"]
    third = _sign_up(client, "fr118_long")
    assert client.post(f"/admin/users/{third['user_id']}/approve", headers=auth_headers,
                       json={"note": "x" * 501}).status_code == 422
    assert client.post(f"/admin/users/{third['user_id']}/approve", headers=auth_headers).status_code == 200  # no note: fine


# ── FR2.1 ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_fr2_1_a_donor_is_one_per_tag_and_farm(client, auth_headers):
    tag = f"D-{next_et_number()}"
    a = client.post("/donors/", headers=auth_headers, json={"tag_id": tag, "farm_location": "Farm A"})
    assert a.status_code == 201 and a.json()["farm_location"] == "Farm A"
    assert client.post("/donors/", headers=auth_headers, json={"tag_id": tag, "farm_location": "Farm B"}).status_code == 201
    assert client.post("/donors/", headers=auth_headers, json={"tag_id": tag, "farm_location": "Farm A"}).status_code == 409
    assert client.post("/donors/", headers=auth_headers, json={"tag_id": tag}).status_code == 201
    assert client.post("/donors/", headers=auth_headers, json={"tag_id": tag}).status_code == 409
    moved = client.put(f"/donors/{a.json()['donor_id']}", headers=auth_headers, json={"farm_location": "Farm B"})
    assert moved.status_code == 409  # Farm B already has that tag


# ── FR2.7 and FR2.8 ────────────────────────────────────────────────────────────────────────────────────────────────

def _transfer(client, h, **fields):
    recipient = fields.pop("recipient_id", None) or client.post(
        "/recipients/", headers=h, json={"tag_id": f"R-{next_et_number()}", "farm_location": fields.get("farm_location")}
    ).json()["recipient_id"]
    body = {"et_number": next_et_number(), "et_date": _day(40), "recipient_id": recipient, **fields}
    made = client.post("/transfers/", headers=h, json=body)
    assert made.status_code == 201, made.text
    return made.json()


def _found(client, h, **params):
    return {t["transfer_id"] for t in client.get("/transfers/", headers=h, params={"page_size": 100, **params}).json()["items"]}


def test_fr2_7_a_case_is_found_by_any_of_its_names(client, auth_headers):
    h = auth_headers
    donor = client.post("/donors/", headers=h, json={"tag_id": f"SRCH-DON-{next_et_number()}", "farm_location": "Farm S"}).json()
    sire = client.post("/sires/", headers=h, json={"name": f"Search Bull {next_et_number()}"}).json()
    embryo = client.post("/embryos/", headers=h, json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Transferable",
                                                       "donor_id": donor["donor_id"], "sire_id": sire["sire_id"]}).json()
    farm_client = client.post("/clients/", headers=h, json={"name": f"Searchable Dairy {next_et_number()}"}).json()
    cow = client.post("/recipients/", headers=h, json={"tag_id": f"OLDTAG-{next_et_number()}", "farm_location": "Farm S"}).json()
    t = _transfer(client, h, recipient_id=cow["recipient_id"], embryo_id=embryo["embryo_id"],
                  client_id=farm_client["client_id"], farm_location="Farm S")
    for term in (str(t["et_number"])[2:], cow["tag_id"].lower(), donor["tag_id"][5:], sire["name"].upper()[:10],
                 farm_client["name"][:12], "farm s"):
        assert t["transfer_id"] in _found(client, h, search=term), term
    renamed = client.put(f"/recipients/{cow['recipient_id']}", headers=h, json={"tag_id": f"NEWTAG-{next_et_number()}"})
    assert renamed.status_code == 200
    assert t["transfer_id"] in _found(client, h, search=cow["tag_id"])  # the earlier tag still finds her
    assert t["transfer_id"] in _found(client, h, search=renamed.json()["tag_id"])
    assert t["transfer_id"] not in _found(client, h, search="nothing-like-this")


def test_fr2_7_a_pooled_sessions_donor_and_an_external_identifier_find_the_case(client, auth_headers):
    h = auth_headers
    tags = [f"POOL-{next_et_number()}" for _ in range(2)]
    donors = [client.post("/donors/", headers=h, json={"tag_id": tag}).json()["donor_id"] for tag in tags]
    session = client.post("/opu-sessions/", headers=h, json={"donor_ids": donors, "opu_date": _day(50)}).json()
    embryo = client.post("/embryos/", headers=h, json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Transferable",
                                                       "opu_id": session["opu_id"]}).json()
    pooled = _transfer(client, h, embryo_id=embryo["embryo_id"])
    assert pooled["transfer_id"] in _found(client, h, search=tags[1])
    ident = f"EMB-SRCH-{next_et_number()}"
    manual = client.post("/intake/manual", headers=h, json={"source_reference": "Search test fixture", "record": {
        "et_number": next_et_number(), "et_date": _day(45), "recipient_tag": f"R-{next_et_number()}",
        "farm_location": "Farm I", "embryo_stage": 6, "embryo_grade": 1, "embryo_identifier": ident}})
    assert manual.status_code == 201, manual.text
    assert manual.json()["transfer_id"] in _found(client, h, search=ident[4:])


def test_fr2_8_the_filters_combine(client, auth_headers):
    h = auth_headers
    c1 = client.post("/clients/", headers=h, json={"name": f"Filter Client {next_et_number()}"}).json()["client_id"]
    farm = f"Filter Farm {next_et_number()}"
    old = _transfer(client, h, farm_location=farm, client_id=c1, et_date=_day(200))
    new = _transfer(client, h, farm_location=farm, client_id=c1, et_date=_day(30))
    other_farm = _transfer(client, h, farm_location="Elsewhere", client_id=c1, et_date=_day(30))
    assert _found(client, h, farm=farm.upper()) >= {old["transfer_id"], new["transfer_id"]}
    assert other_farm["transfer_id"] not in _found(client, h, farm=farm)
    assert _found(client, h, client_id=c1) >= {old["transfer_id"], new["transfer_id"], other_farm["transfer_id"]}
    recent = _found(client, h, farm=farm, client_id=c1, date_from=_day(60), date_to=_day(0))
    assert new["transfer_id"] in recent and old["transfer_id"] not in recent
    earlier = _found(client, h, farm=farm, date_to=_day(100))  # the end of the range alone
    assert old["transfer_id"] in earlier and new["transfer_id"] not in earlier
    assert client.get("/transfers/", headers=h, params={"date_from": _day(1), "date_to": _day(10)}).status_code == 422


# ── FR2.12 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_fr2_12_media_and_suppliers_come_from_their_lists(client, auth_headers):
    h = auth_headers
    donor = client.post("/donors/", headers=h, json={"tag_id": f"LIST-{next_et_number()}"}).json()
    session = client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": _day(20)}).json()
    path = f"/lab/opu-sessions/{session['opu_id']}/ivm-batches"
    refused = client.post(path, headers=h, json={"ivm_date": _day(20), "medium": "TCM-199 Plus"})
    assert refused.status_code == 422 and "FR2.12" in refused.json()["detail"]
    added = client.post("/lists/culture_medium", headers=h, json={"name": "TCM-199 Plus"})
    assert added.status_code == 201
    assert client.post("/lists/culture_medium", headers=h, json={"name": "tcm-199 plus"}).status_code == 409
    site = client.post("/laboratories/", headers=h, json={"name": f"LIST-LAB-{next_et_number()}"}).json()
    ivm = client.post(path, headers=h, json={"ivm_date": _day(20), "medium": "tcm-199 PLUS",
                                             "laboratory_id": site["laboratory_id"]})
    assert ivm.status_code == 201, ivm.text
    assert ivm.json()["medium"] == "TCM-199 Plus" and ivm.json()["laboratory_id"] == site["laboratory_id"]
    ivf = client.post("/ivf-batches/", headers=h, json={"opu_id": session["opu_id"], "ivm_batch_id": ivm.json()["ivm_batch_id"],
                                                        "ivf_date": _day(19), "culture_media": "Unlisted medium"})
    assert ivf.status_code == 422
    assert client.patch(f"/lists/culture_medium/{added.json()['item_id']}", headers=h, json={"active": False}).status_code == 200
    assert client.post(path, headers=h, json={"ivm_date": _day(20), "medium": "TCM-199 Plus"}).status_code == 422  # retired
    # The batch that holds the retired entry is still edited in its other fields, the form sending its medium back;
    # changing another batch to it is refused.
    kept = client.patch(f"/lab/ivm-batches/{ivm.json()['ivm_batch_id']}", headers=h,
                        json={"medium": "TCM-199 Plus", "notes": "edited after the medium was retired"})
    assert kept.status_code == 200 and kept.json()["medium"] == "TCM-199 Plus", kept.text
    client.post("/lists/culture_medium", headers=h, json={"name": "SOF"})
    other = client.post(path, headers=h, json={"ivm_date": _day(20), "medium": "SOF"}).json()
    assert client.patch(f"/lab/ivm-batches/{other['ivm_batch_id']}", headers=h,
                        json={"medium": "TCM-199 Plus"}).status_code == 422
    names = [i["name"] for i in client.get("/lists/culture_medium", headers=h).json()]
    assert "TCM-199 Plus" not in names
    assert "TCM-199 Plus" in [i["name"] for i in client.get("/lists/culture_medium", headers=h,
                                                             params={"include_inactive": True}).json()]
    assert client.post("/sires/", headers=h, json={"name": f"Listed Bull {next_et_number()}",
                                                   "semen_supplier": "Not a supplier"}).status_code == 422
    client.post("/lists/semen_supplier", headers=h, json={"name": "Genus ABS"})
    sire = client.post("/sires/", headers=h, json={"name": f"Listed Bull {next_et_number()}", "semen_supplier": "genus abs"})
    assert sire.status_code == 201 and sire.json()["semen_supplier"] == "Genus ABS"
    assert client.get("/lists/colours", headers=h).status_code == 422


def test_fr2_12_the_lists_are_read_by_staff_and_kept_by_the_laboratory(client, auth_headers, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "fr212_vet", "veterinarian")
    db_session.commit()
    vet = headers(login(client, "fr212_vet"))
    assert client.get("/lists/semen_supplier", headers=vet).status_code == 200
    assert client.post("/lists/semen_supplier", headers=vet, json={"name": "Vet's supplier"}).status_code == 403


# ── FR2.16 ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_fr2_16_heat_observed_is_unknown_unless_said(client, auth_headers):
    h = auth_headers
    unknown = _transfer(client, h)
    assert unknown["heat_observed"] is None
    yes = _transfer(client, h, heat_observed=True)
    no = _transfer(client, h, heat_observed=False)
    assert yes["heat_observed"] is True and no["heat_observed"] is False
    # An edit sets a recorded answer back to Unknown (the form sends null for Unknown).
    back = client.put(f"/transfers/{yes['transfer_id']}", headers=h, json={"heat_observed": None})
    assert back.status_code == 200 and back.json()["heat_observed"] is None, back.text
