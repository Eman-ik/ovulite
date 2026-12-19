"""A client follows their order on the public page with its tracking ID (owner, 13 December 2026; DEC-191)."""
from __future__ import annotations

import json
import re
from datetime import date

from app.auth.throttle import reset_throttle
from app.models.client_order import ClientOrder
from app.models.et_transfer import ETTransfer
from app.services import order_tracking

from ..et_numbers import next_et_number
from .test_order_spine import _client, _day, _ok, _order
from .two_organizations import add_user, headers, login

CODE = re.compile(r"^TRK-[23456789ABCDEFGHJKMNPQRSTUVWXYZ]{4}-[23456789ABCDEFGHJKMNPQRSTUVWXYZ]{4}-[23456789ABCDEFGHJKMNPQRSTUVWXYZ]{4}$")


def _track(client, code, expected=200):
    answer = client.post("/public/track", json={"tracking_code": code})
    assert answer.status_code == expected, answer.text
    return answer.json()


def test_every_new_order_has_its_own_tracking_id_which_only_administrators_see(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    first = _order(client, h, purpose="Embryo transfer", storage_months=12)
    second = _order(client, h, purpose="Embryo transfer", storage_months=12)
    assert CODE.match(first["tracking_code"]) and CODE.match(second["tracking_code"])
    assert first["tracking_code"] != second["tracking_code"]
    # An order saved without the API is given one too, on its flush.
    row = ClientOrder(organization_id=admin_org_id, client_id=first["client_id"], pregnancies_ordered=1)
    db_session.add(row)
    db_session.flush()
    assert CODE.match(row.tracking_code)
    # A request cannot write it.
    refused = client.post("/orders/", headers=h, json={"client_id": first["client_id"], "pregnancies_ordered": 1,
                                                       "tracking_code": "TRK-AAAA-AAAA-AAAA"})
    assert refused.status_code == 422


def test_staff_who_are_not_administrators_do_not_see_it(client, auth_headers, db_session, admin_org_id):
    order = _order(client, auth_headers, purpose="Embryo transfer", storage_months=12)
    add_user(db_session, admin_org_id, "tracking_vet", "veterinarian")
    vet = headers(login(client, "tracking_vet"))
    assert client.get(f"/orders/{order['order_id']}", headers=vet).json()["tracking_code"] is None
    assert all(o["tracking_code"] is None for o in client.get("/orders/", headers=vet).json()["items"])
    assert client.post(f"/orders/{order['order_id']}/tracking-code", headers=vet,
                       params={"version": order["version"]}).status_code == 403


def test_the_public_answer_holds_no_name_tag_et_number_or_count(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    owner = _client(client, h, name="Tracking Farm Owner")
    donor_tag = f"TRKD-{next_et_number()}"
    order = _order(client, h, client_id=owner["client_id"], purpose="Embryo transfer", storage_months=12,
                   donor_supplied_by="Client", client_farm="Tracking Farm", client_donors=[donor_tag])
    line = order["lines"][0]["line_id"]
    et = next_et_number()
    db_session.add(ETTransfer(organization_id=admin_org_id, et_number=et, et_date=date.fromisoformat(_day(30)),
                              order_line_id=line, pc1_result="Pregnant", pc1_date=date.fromisoformat(_day(1))))
    db_session.flush()

    body = _track(client, order["tracking_code"])
    assert set(body) == {"order_code", "status", "ended_on", "order_date", "tracks", "pregnancies", "last_updated"}
    assert body["order_code"] == order["code"] and body["status"] == "Received"  # New, in the client's word
    [track] = body["tracks"]
    assert track["service"] == "Embryo transfer"
    stages = {s["key"]: s for s in track["stages"]}
    assert list(stages) == ["order", "opu", "ivf", "embryos", "transfer", "first_check", "second_check", "handover"]
    assert stages["transfer"]["state"] == "done" and stages["transfer"]["completed_on"] == _day(30)
    assert stages["first_check"]["state"] == "done" and stages["second_check"]["state"] == "now"
    assert body["pregnancies"]["ordered"] == 1 and body["pregnancies"]["pregnant_at_first_check"] == 1
    assert body["pregnancies"]["confirmed"] == 0

    text = json.dumps(body)
    for secret in ("Tracking Farm", donor_tag, f"ET {et}", f'"{et}"', '"who"', '"detail"', "terms", "notes"):
        assert secret not in text, secret


def test_a_wrong_id_finds_nothing_and_the_id_is_read_as_typed(client, auth_headers):
    order = _order(client, auth_headers, purpose="Embryo transfer", storage_months=12)
    code = order["tracking_code"]
    assert _track(client, "TRK-2222-3333-4444", 404)["detail"].startswith("No order has this tracking ID")
    assert _track(client, "not an id", 404)
    # Lower case, spaces and no prefix are the same ID.
    typed = code.removeprefix("TRK-").replace("-", " ").lower()
    assert _track(client, f"  {typed} ")["order_code"] == order["code"]


def test_an_address_is_stopped_after_ten_tries_a_minute(client):
    reset_throttle()
    for _ in range(10):
        _track(client, "TRK-2222-3333-4444", 404)
    assert client.post("/public/track", json={"tracking_code": "TRK-2222-3333-4444"}).status_code == 429
    reset_throttle()


def test_a_new_id_replaces_the_old_one(client, auth_headers):
    h = auth_headers
    order = _order(client, h, purpose="Embryo transfer", storage_months=12)
    old = order["tracking_code"]
    stale = client.post(f"/orders/{order['order_id']}/tracking-code", headers=h, params={"version": order["version"] + 5})
    assert stale.status_code == 409
    new = _ok(client.post(f"/orders/{order['order_id']}/tracking-code", headers=h, params={"version": order["version"]}), 200)
    assert CODE.match(new["tracking_code"]) and new["tracking_code"] != old
    _track(client, old, 404)
    assert _track(client, new["tracking_code"])["order_code"] == order["code"]


def test_a_cancelled_order_shows_its_status_and_day(client, auth_headers):
    h = auth_headers
    order = _order(client, h, purpose="Embryo transfer", storage_months=12)
    version = client.get(f"/orders/{order['order_id']}", headers=h).json()["version"]
    _ok(client.put(f"/orders/{order['order_id']}", headers=h, params={"version": version},
                   json={"status": "Cancelled", "cancel_reason": "The client changed plans"}), 200)
    body = _track(client, order["tracking_code"])
    assert body["status"] == "Cancelled" and body["ended_on"] == date.today().isoformat()
    assert "changed plans" not in json.dumps(body)  # the reason is the programme's, not shown
    stages = {s["key"]: s for s in body["tracks"][0]["stages"]}
    assert stages["order"]["state"] == "done"


def test_an_insemination_order_has_its_own_stages(client, auth_headers):
    order = _order(client, auth_headers, purpose="Insemination")
    [track] = _track(client, order["tracking_code"])["tracks"]
    assert track["service"] == "Insemination"
    assert [s["key"] for s in track["stages"]] == ["order", "insemination", "first_check", "second_check", "handover"]
    assert [s["label"] for s in track["stages"]][1] == "Insemination"


def test_the_code_is_normalised_or_refused():
    assert order_tracking.normalise("trk-abcd-efgh-jkmn") == "TRK-ABCD-EFGH-JKMN"
    assert order_tracking.normalise("TRK-0000-1111-OOOO") is None  # letters it never uses
    assert order_tracking.normalise("TRK-ABCD") is None
