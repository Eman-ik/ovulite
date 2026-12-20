"""Regression: the review's P2, phase 1 (owner, 12 December 2026; DEC-186).

* **N8, the server's clock.** In production the API does not start without ``TZ``, nor at UTC unless
  ``OVULITE_ALLOW_UTC=true``: every date rule uses the server's today.
* **N7, a recipient gone after her plan.** A planned transfer whose recipient is recorded sold, dead, culled or
  deactivated by its day says so at once, on the plan and on the bell of the veterinarians and the administrators.
* **N6, a failed transfer.** A transfer whose embryo was not deposited is recorded on its own day; it takes no check, is
  left out of the rate and counted on its own, and is a failed record on its order.
* **N4, an order's breed after its work.** A breed the order asks for does not change while records that agreed with
  the old one would disagree with the new one.
"""
from datetime import date, timedelta

from app.models import ETTransfer
from app.services import outcome_counts, outsider_results
from app.services.server_clock import refusal

from ..et_numbers import next_et_number
from .test_dec_182 import _embryo
from .test_dec_184 import _plan, _recipient
from .test_order_progress import _client, _line, _link, _order
from .two_organizations import add_user, headers, login

TODAY = date.today()


# ── N8 ───────────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_production_needs_the_organizations_time_zone():
    five = timedelta(hours=5)
    assert refusal({"ENVIRONMENT": "development"}, timedelta(0)) is None  # the machine's own clock
    assert refusal({"ENVIRONMENT": "test"}, timedelta(0)) is None
    assert "TZ is not set" in refusal({"ENVIRONMENT": "production"}, five)
    assert "UTC" in refusal({"ENVIRONMENT": "production", "TZ": "UTC"}, timedelta(0))
    assert refusal({"ENVIRONMENT": "production", "TZ": "UTC", "OVULITE_ALLOW_UTC": "true"}, timedelta(0)) is None
    assert refusal({"ENVIRONMENT": "production", "TZ": "Asia/Karachi"}, five) is None
    assert refusal({"ENVIRONMENT": "production", "TZ": "HOST-05:00"}, five) is None  # the demo's, from demo.ps1


# ── N7 ───────────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_plan_says_at_once_that_its_recipient_is_gone(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    cow = _recipient(client, h)
    embryo = _embryo(db_session, admin_org_id, None)
    plan = _plan(client, h, cow, embryo.embryo_id)
    assert plan["recipient_gone"] is None

    def bell(hh):
        return {a["key"]: a for a in client.get("/notifications/checks", headers=hh).json()["alerts"]}

    assert "plan_recipient_gone" not in bell(h)
    version = client.get(f"/recipients/{cow}", headers=h).json()["version"]
    sold = client.post(f"/recipients/{cow}/status", headers=h, params={"version": version},
                       json={"status": "Sold or moved", "status_date": TODAY.isoformat(), "reason": "Sold at the market"})
    assert sold.status_code == 200, sold.text

    listed = {p["planned_id"]: p for p in client.get("/vet/planned-transfers", headers=h).json()}
    assert "sold or moved" in listed[plan["planned_id"]]["recipient_gone"]
    worklist = client.get("/vet/worklist", headers=h).json()["planned_transfers"]
    assert any(p["planned_id"] == plan["planned_id"] and p["recipient_gone"] for p in worklist)

    alert = bell(h)["plan_recipient_gone"]
    assert (alert["kind"], alert["severity"], alert["transfer_ids"]) == ("plan", "critical", [plan["planned_id"]])
    assert alert["labels"][0].startswith(client.get(f"/recipients/{cow}", headers=h).json()["tag_id"])
    vet = add_user(db_session, admin_org_id, "n7_vet", "veterinarian")
    lab = add_user(db_session, admin_org_id, "n7_lab", "embryologist")
    assert "plan_recipient_gone" in bell(headers(login(client, vet.username)))
    # The vets' work, not the lab's, who are told of no check or plan since DEC-197.
    assert client.get("/notifications/checks", headers=headers(login(client, lab.username))).status_code == 403

    # Cancelled, the plan leaves the bell.
    cancelled = client.post(f"/vet/planned-transfers/{plan['planned_id']}/cancel", headers=h,
                            params={"version": listed[plan["planned_id"]]["version"]},
                            json={"reason": "Her owner sold her", "embryo_fate": "Returned to stock"})
    assert cancelled.status_code == 200, cancelled.text
    assert "plan_recipient_gone" not in bell(h)


# ── N6 ───────────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_failed_transfer_takes_no_check_and_fails_on_its_order(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, delivered_basis="Second check")
    line = _line(client, h, order["order_id"])["lines"][0]["line_id"]
    day = TODAY - timedelta(days=3)
    transfer = ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=day, client_id=farm.client_id)
    db_session.add(transfer)
    db_session.flush()
    _link(client, h, line, transfer.transfer_id)

    def record(on):
        return client.post(f"/vet/transfers/{transfer.transfer_id}/lost-to-follow-up", headers=h,
                           json={"lost_on": on.isoformat(), "reason": "Failed", "note": "Catheter blocked"})

    def public_ids():
        return {r.transfer_id for r in outsider_results.load_rows(db_session, admin_org_id)}

    assert transfer.transfer_id in public_ids()
    late = record(TODAY)
    assert late.status_code == 422 and "transfer's day" in late.json()["detail"]
    assert record(day).status_code == 200
    # No embryo was placed, so outsiders' figures count it nowhere: not a transfer, not "could not be checked".
    assert transfer.transfer_id not in public_ids()

    db_session.refresh(transfer)
    counts = outcome_counts.first_check([transfer])
    assert (counts["failed_transfer"], counts["lost_to_follow_up"], counts["awaiting"]) == (1, 0, 0)
    assert "1 failed transfer (embryo not deposited)" in outcome_counts.left_out(counts)

    detail = client.get(f"/orders/{order['order_id']}", headers=h).json()
    mine = next(r for ln in detail["lines"] for r in ln["records"] if r["record_id"] == transfer.transfer_id)
    assert (mine["state"], mine["detail"]) == ("failed", "Transfer failed: embryo not deposited")
    assert detail["progress"]["awaiting_result"] == 0

    timeline = client.get(f"/case-timeline/{transfer.transfer_id}/timeline", headers=h)
    assert timeline.status_code == 200, timeline.text
    assert "failed_transfer" in timeline.text and "Catheter blocked" in timeline.text


# ── N4 ───────────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_an_orders_breed_does_not_change_against_its_work(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    farm = _client(db_session, admin_org_id)
    order = _order(client, h, farm.client_id, purpose="Embryo transfer", recipient_breed="Cholistani",
                   new_breeds=["Cholistani", "Sahiwal"])
    oid, line = order["order_id"], order["lines"][0]["line_id"]

    def change(breed):
        version = client.get(f"/orders/{oid}", headers=h).json()["version"]
        return client.put(f"/orders/{oid}", headers=h, params={"version": version}, json={"recipient_breed": breed})

    # No work yet: the breed may change, and back.
    assert change("Sahiwal").status_code == 200
    assert change("Cholistani").status_code == 200

    cow = _recipient(client, h, "Cholistani")
    transfer = ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=TODAY, recipient_id=cow)
    db_session.add(transfer)
    db_session.flush()
    _link(client, h, line, transfer.transfer_id)

    refused = change("Sahiwal")
    assert refused.status_code == 409, refused.text
    assert "is Cholistani" in refused.json()["detail"] and "(transfer)" in refused.json()["detail"]
    assert client.get(f"/orders/{oid}", headers=h).json()["recipient_breed"] == "Cholistani"

    # A recipient whose breed is not recorded does not hold the order's breed.
    other = _order(client, h, farm.client_id, purpose="Embryo transfer", recipient_breed="Cholistani")
    unknown = _recipient(client, h)
    t2 = ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=TODAY, recipient_id=unknown)
    db_session.add(t2)
    db_session.flush()
    _link(client, h, other["lines"][0]["line_id"], t2.transfer_id)
    version = client.get(f"/orders/{other['order_id']}", headers=h).json()["version"]
    assert client.put(f"/orders/{other['order_id']}", headers=h, params={"version": version},
                      json={"recipient_breed": "Sahiwal"}).status_code == 200
