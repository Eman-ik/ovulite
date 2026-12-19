"""Regression: the frozen embryo bank (SRS FR3.16 to FR3.20, FR3.23, BR3.20; migration 029, PLAN step 3.2, DEC-101).

A frozen embryo had a freezing date and a cane number and nothing else. Now it has one place in the bank (one embryo
per straw), its freezing details, an owner, every move with date and person, and one thaw that takes it out of the bank;
a frozen embryo is transferred only after its thaw is recorded, and what was never recorded is said so.
"""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import AuditEvent, Client, ClientOrder, ClientOrderLine, Embryo, EmbryoThaw
from tests.et_numbers import next_et_number

from .two_organizations import add_user, headers, login

TODAY = date.today()
NOW = datetime.now(timezone.utc)


def _place(client, h, **names):
    tank = names.pop("tank", f"T{next_et_number()}")
    body = {"tank": tank, "canister": "C", "cane": "1", "position": "1", **names}
    created = client.post("/storage-locations/", headers=h, json=body)
    assert created.status_code == 201, created.text
    return created.json()


def _frozen(client, h, **fields):
    body = {"stage": 7, "grade": 1, "fresh_or_frozen": "Frozen", "status": "Frozen", "origin": "Brought in",
            "freezing_date": (TODAY - timedelta(days=30)).isoformat(), **fields}
    created = client.post("/embryos/", headers=h, json=body)
    assert created.status_code == 201, created.text
    return created.json()["embryo_id"]


def _store(client, h, embryo, place, days_ago=20):
    stored = client.post(f"/embryos/{embryo}/moves", headers=h,
                         json={"to_location_id": place["location_id"], "moved_on": (TODAY - timedelta(days=days_ago)).isoformat()})
    assert stored.status_code == 201, stored.text
    return stored.json()


def _thaw(client, h, embryo, survived=True, **fields):
    return client.post(f"/embryos/{embryo}/thaw", headers=h,
                       json={"thawed_at": (NOW - timedelta(hours=1)).isoformat(), "survived": survived, **fields})


def _recipient(client, h):
    return client.post("/recipients/", headers=h, json={"tag_id": f"BANK-{next_et_number()}"}).json()["recipient_id"]


def _transfer(client, h, embryo):
    return client.post("/transfers/", headers=h, json={"et_number": next_et_number(), "et_date": TODAY.isoformat(),
                                                       "recipient_id": _recipient(client, h), "embryo_id": embryo})


def test_storage_places_are_a_controlled_list(client, auth_headers):
    place = _place(client, auth_headers, tank="LIST-1")
    assert place["label"] == "Tank LIST-1 · Canister C · Cane 1 · Straw 1" and place["embryo_id"] is None
    again = client.post("/storage-locations/", headers=auth_headers,
                        json={"tank": "LIST-1", "canister": "C", "cane": "1", "position": "1"})
    assert again.status_code == 409
    embryo = _frozen(client, auth_headers)
    _store(client, auth_headers, embryo, place)
    listed = {p["location_id"]: p for p in client.get("/storage-locations/", headers=auth_headers).json()}
    assert listed[place["location_id"]]["embryo_id"] == embryo
    assert place["location_id"] not in {p["location_id"] for p in
                                        client.get("/storage-locations/", headers=auth_headers, params={"free_only": True}).json()}
    held = client.delete(f"/storage-locations/{place['location_id']}", headers=auth_headers)
    assert held.status_code == 409 and f"embryo {embryo}" in held.text
    free = _place(client, auth_headers)
    assert client.delete(f"/storage-locations/{free['location_id']}", headers=auth_headers).status_code == 204
    assert free["location_id"] not in {p["location_id"] for p in client.get("/storage-locations/", headers=auth_headers).json()}


def test_a_frozen_embryo_is_placed_and_moved_with_the_date_and_person(client, auth_headers, db_session, admin_org_id):
    first, second = _place(client, auth_headers), _place(client, auth_headers)
    embryo = _frozen(client, auth_headers)
    record = _store(client, auth_headers, embryo, first, days_ago=20)
    assert record["location"] == first["label"] and record["moves"][0]["from_location"] is None
    moved = _store(client, auth_headers, embryo, second, days_ago=10)
    assert moved["location"] == second["label"]
    assert [(m["from_location"], m["to_location"], m["recorded_by"]) for m in moved["moves"]] == [
        (None, first["label"], "admin"), (first["label"], second["label"], "admin")]
    other = _frozen(client, auth_headers)
    taken = client.post(f"/embryos/{other}/moves", headers=auth_headers,
                        json={"to_location_id": second["location_id"], "moved_on": TODAY.isoformat()})
    code = client.get(f"/embryos/{embryo}", headers=auth_headers).json()["code"]  # named by its code (DEC-188)
    assert taken.status_code == 409 and f"holds embryo {code};" in taken.text
    audited = db_session.query(AuditEvent).filter_by(organization_id=admin_org_id, target_type="embryo_move").count()
    assert audited == 2  # every move is audited (FR3.19)


# The refused write rolls back the test's own transaction; the harness then warns that it is already gone.
@pytest.mark.filterwarnings("ignore:transaction already deassociated from connection")
def test_one_embryo_per_straw_even_at_the_database(client, auth_headers, db_session):
    place = _place(client, auth_headers)
    first, second = _frozen(client, auth_headers), _frozen(client, auth_headers)
    _store(client, auth_headers, first, place)
    db_session.get(Embryo, second).storage_location_id = place["location_id"]
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_a_thaw_takes_the_embryo_out_of_the_bank_once(client, auth_headers):
    place = _place(client, auth_headers)
    embryo = _frozen(client, auth_headers)
    _store(client, auth_headers, embryo, place)
    thawed = _thaw(client, auth_headers, embryo, stage=7, grade=2)
    assert thawed.status_code == 201, thawed.text
    record = thawed.json()
    assert record["status"] == "Thawed" and record["location"] == "out of the bank (Thawed)"
    assert record["thaw"]["survived"] is True and record["thaw"]["from_location"] == place["label"]
    assert record["thaw"]["stage"] == 7 and record["thaw"]["grade"] == 2
    assert client.get("/storage-locations/", headers=auth_headers, params={"free_only": True}).json()  # straw is free
    assert _thaw(client, auth_headers, embryo).status_code == 409  # thawed once
    assert client.post(f"/embryos/{embryo}/moves", headers=auth_headers,
                       json={"to_location_id": place["location_id"], "moved_on": TODAY.isoformat()}).status_code == 409
    refrozen = client.patch(f"/lab/embryos/{embryo}/status", headers=auth_headers, json={"status": "Frozen"})
    assert refrozen.status_code == 409 and "never frozen again" in refrozen.text


def test_a_failed_thaw_discards_the_embryo(client, auth_headers):
    embryo = _frozen(client, auth_headers)
    failed = _thaw(client, auth_headers, embryo, survived=False)
    assert failed.status_code == 201 and failed.json()["status"] == "Discarded"
    assert client.get(f"/embryos/{embryo}", headers=auth_headers).json()["discarded_reason"] == "failed thaw"
    refused = _transfer(client, auth_headers, embryo)
    assert refused.status_code == 409 and "Discarded (failed thaw)" in refused.text


def test_br3_20_a_frozen_embryo_is_transferred_only_after_its_thaw(client, auth_headers, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "bank_vet", "veterinarian")
    vet = headers(login(client, "bank_vet"))
    embryo = _frozen(client, auth_headers)
    refused = _transfer(client, vet, embryo)
    assert refused.status_code == 409 and "Record its thaw first" in refused.text
    assert _thaw(client, vet, embryo).status_code == 201  # the veterinarian thaws at the transfer (DEC-82)
    done = _transfer(client, vet, embryo)
    assert done.status_code == 201, done.text
    db_session.expire_all()
    assert db_session.query(EmbryoThaw).filter_by(embryo_id=embryo).one().transfer_id == done.json()["transfer_id"]
    # Undoing the transfer: a thawed embryo goes back to Thawed, never to Frozen.
    assert client.delete(f"/transfers/{done.json()['transfer_id']}", headers=vet,
                         params={"reason": "entered twice"}).status_code == 204
    db_session.expire_all()
    assert db_session.get(Embryo, embryo).status == "Thawed"
    assert db_session.query(EmbryoThaw).filter_by(embryo_id=embryo).one().transfer_id is None


def test_veterinarians_thaw_but_do_not_keep_the_bank(client, auth_headers, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "bank_vet2", "veterinarian")
    vet = headers(login(client, "bank_vet2"))
    place = _place(client, auth_headers)
    embryo = _frozen(client, auth_headers)
    assert client.post(f"/embryos/{embryo}/moves", headers=vet,
                       json={"to_location_id": place["location_id"], "moved_on": TODAY.isoformat()}).status_code == 403
    assert client.get("/storage-locations/", headers=vet).status_code == 403
    assert client.get(f"/embryos/{embryo}/bank", headers=vet).status_code == 200


def test_fr3_18_a_client_owned_embryo_has_its_order_line_and_a_storage_end(client, auth_headers, db_session,
                                                                           admin_org_id):
    owner, other = (Client(organization_id=admin_org_id, name=f"BANK-CL-{next_et_number()}") for _ in range(2))
    db_session.add_all([owner, other])
    db_session.flush()
    order = ClientOrder(organization_id=admin_org_id, client_id=owner.client_id)
    db_session.add(order)
    db_session.flush()
    line = ClientOrderLine(organization_id=admin_org_id, order_id=order.order_id)
    db_session.add(line)
    db_session.flush()
    frozen_on = TODAY - timedelta(days=30)
    embryo = _frozen(client, auth_headers, owner_client_id=owner.client_id, order_line_id=line.line_id,
                     freezing_date=frozen_on.isoformat())
    record = client.get(f"/embryos/{embryo}/bank", headers=auth_headers).json()
    assert record["owner"] == owner.name and record["order_line_id"] == line.line_id
    assert record["storage_end_date"] == frozen_on.replace(year=frozen_on.year + 2).isoformat()
    by_line = _frozen(client, auth_headers, order_line_id=line.line_id)  # the line names its client
    assert client.get(f"/embryos/{by_line}/bank", headers=auth_headers).json()["owner_client_id"] == owner.client_id
    mismatched = client.post("/embryos/", headers=auth_headers, json={"origin": "Brought in",
                                                                      "fresh_or_frozen": "Frozen", "status": "Frozen", "owner_client_id": other.client_id, "order_line_id": line.line_id})
    assert mismatched.status_code == 422 and "another client" in mismatched.text


def test_dates_follow_dr5(client, auth_headers):
    embryo = _frozen(client, auth_headers, freezing_date=(TODAY - timedelta(days=5)).isoformat())
    early = client.post(f"/embryos/{embryo}/thaw", headers=auth_headers,
                        json={"thawed_at": (NOW - timedelta(days=10)).isoformat(), "survived": True})
    assert early.status_code == 422 and "follows the freezing" in early.text
    future = client.post(f"/embryos/{embryo}/moves", headers=auth_headers, json={
        "to_location_id": _place(client, auth_headers)["location_id"], "moved_on": (TODAY + timedelta(days=1)).isoformat()})
    assert future.status_code == 422
    ahead = client.post("/embryos/", headers=auth_headers, json={"origin": "Brought in", "fresh_or_frozen": "Frozen",
                                                                 "freezing_date": (TODAY + timedelta(days=1)).isoformat()})
    assert ahead.status_code == 422


def test_fr3_23_what_was_never_recorded_is_said_so(client, auth_headers):
    embryo = client.post("/embryos/", headers=auth_headers,
                         json={"origin": "Brought in", "stage": 7, "grade": 1, "fresh_or_frozen": "Frozen", "status": "Frozen"}).json()["embryo_id"]
    record = client.get(f"/embryos/{embryo}/bank", headers=auth_headers).json()
    assert (record["location"], record["freezing"], record["owner"]) == (
        "location not recorded", "freezing date not recorded", "the programme")
    rows = client.get("/lab/inventory", headers=auth_headers, params={"page_size": 100}).json()["rows"]
    row = next(r for r in rows if r["embryo_id"] == embryo)
    assert (row["storage_location"], row["owner"]) == ("location not recorded", "the programme")


def test_the_lifecycle_refuses_shortcuts(client, auth_headers):
    embryo = _frozen(client, auth_headers)
    out = client.patch(f"/lab/embryos/{embryo}/status", headers=auth_headers, json={"status": "Transferable"})
    assert out.status_code == 409 and "by its thaw" in out.text
    assert client.put(f"/embryos/{embryo}", headers=auth_headers, json={"status": "Thawed"}).status_code == 409
    born_thawed = client.post("/embryos/", headers=auth_headers, json={"origin": "Brought in", "fresh_or_frozen": "Frozen", "status": "Thawed"})
    assert born_thawed.status_code == 409
    fresh = client.post("/embryos/", headers=auth_headers, json={"origin": "Brought in", "fresh_or_frozen": "Fresh", "status": "Transferable"})
    assert _thaw(client, auth_headers, fresh.json()["embryo_id"]).status_code == 409  # only a frozen embryo is thawed


def test_dr5_a_transfer_follows_its_embryos_freezing(client, auth_headers):
    """FR3.17: the freezing precedes any transfer."""
    embryo = _frozen(client, auth_headers, freezing_date=(TODAY - timedelta(days=3)).isoformat())
    assert _thaw(client, auth_headers, embryo).status_code == 201
    early = client.post("/transfers/", headers=auth_headers, json={
        "et_number": next_et_number(), "et_date": (TODAY - timedelta(days=5)).isoformat(),
        "recipient_id": _recipient(client, auth_headers), "embryo_id": embryo})
    assert early.status_code == 422 and "before its embryo's freezing" in early.text
    assert _transfer(client, auth_headers, embryo).status_code == 201
