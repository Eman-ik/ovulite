"""Transfer rules and the figures that depend on them, checked live (SRS Module 4, FR2.3, FR7.22, FR7.28).

These checks write transfers into the QA copy. They run in file order: the later ones rely on the records the earlier
ones leave behind (a future-dated transfer, a month with transfers but no result).
"""
import datetime as dt
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

import httpx

from tests.e2e.helpers import BASE
from tests.et_numbers import next_et_number

pytestmark = pytest.mark.e2e
TODAY = dt.date.today()


@pytest.fixture(scope="module")
def sample(transfers):
    used = next(t for t in transfers if t.get("embryo_id") and t.get("recipient_id"))
    other = next(t["recipient_id"] for t in transfers if t.get("recipient_id") and t["recipient_id"] != used["recipient_id"])
    return {"used": used, "other_recipient": other}


def new_transfer(client, headers, omit=(), **fields):
    """A new transfer as the veterinarian; a unique ET number is sent unless `omit` names it (SRS FR2.3)."""
    body = {"et_date": str(TODAY), "et_number": next_et_number(), **fields}
    for key in omit:
        body.pop(key, None)
    return client.post("/transfers/", headers=headers["veterinarian"], json=body)


def fresh_recipient(client, headers):
    """A recipient with no transfer yet: one already used may be unavailable (FR4.15)."""
    response = client.post("/recipients/", headers=headers["veterinarian"], json={"tag_id": f"QA-RCP-{next_et_number()}"})
    assert response.status_code == 201, response.text
    return response.json()["recipient_id"]


def test_fr4_13_check_before_transfer_is_refused(client, headers, sample):
    response = new_transfer(client, headers, et_date="2026-06-01", recipient_id=sample["other_recipient"],
                            pc1_date="2026-05-01", pc1_result="Pregnant")
    assert response.status_code == 422


def test_fr4_13_a_recorded_check_before_its_transfer_is_refused(client, headers):
    """The check screen's endpoint, not only the transfer form: a loss cannot precede the transfer either (BR4.9)."""
    transfer = new_transfer(client, headers, et_date=str(TODAY - dt.timedelta(days=30)), recipient_id=fresh_recipient(client, headers))
    assert transfer.status_code == 201, transfer.text
    early = client.post(f"/vet/transfers/{transfer.json()['transfer_id']}/pregnancy-checks", headers=headers["veterinarian"],
                        json={"check_date": str(TODAY - dt.timedelta(days=31)), "result": "Lost"})
    assert early.status_code == 422 and "before its transfer" in early.text, early.text


def test_fr4_2_used_embryo_is_refused(client, headers, sample):
    response = new_transfer(client, headers, embryo_id=sample["used"]["embryo_id"], recipient_id=sample["other_recipient"])
    assert response.status_code in (409, 422)


def _at_once(bodies, headers, path="/transfers/"):
    """Send the records at the same moment, each from its own connection, and return the status codes."""
    start = threading.Barrier(len(bodies))

    def send(body):
        with httpx.Client(base_url=BASE, timeout=120) as own:
            start.wait()
            return own.post(path, headers=headers, json=body).status_code

    with ThreadPoolExecutor(len(bodies)) as pool:
        return sorted(pool.map(send, bodies))


def test_fr4_2_simultaneous_saves_take_an_embryo_and_a_recipient_once(client, headers, admin):
    """SRS FR4.2: two users cannot take the same embryo at the same moment; the recipient rule (FR4.15) holds too."""
    embryo = client.post("/embryos/", headers=admin, json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Transferable"})
    assert embryo.status_code == 201, embryo.text
    one_embryo = [{"et_date": str(TODAY), "et_number": next_et_number(), "embryo_id": embryo.json()["embryo_id"],
                   "recipient_id": fresh_recipient(client, headers)} for _ in range(6)]
    assert _at_once(one_embryo, headers["veterinarian"]) == [201, 409, 409, 409, 409, 409]

    recipient = fresh_recipient(client, headers)
    one_recipient = [{"et_date": str(TODAY), "et_number": next_et_number(), "recipient_id": recipient} for _ in range(6)]
    assert _at_once(one_recipient, headers["veterinarian"]) == [201, 409, 409, 409, 409, 409]


def test_fr4_19_simultaneous_plans_reserve_an_embryo_once(client, headers, admin):
    """SRS FR4.19 (migration 035): six people planning one embryo at once make one plan; the others are refused, and the
    plan that stands is the one the embryo is held for. The partial unique index does it, so it is checked on PostgreSQL."""
    embryo = client.post("/embryos/", headers=admin, json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Transferable"})
    assert embryo.status_code == 201, embryo.text
    embryo_id = embryo.json()["embryo_id"]
    plans = [{"recipient_id": fresh_recipient(client, headers), "embryo_id": embryo_id, "planned_date": str(TODAY)}
             for _ in range(6)]
    assert _at_once(plans, headers["veterinarian"], "/vet/planned-transfers") == [201, 409, 409, 409, 409, 409]
    open_plans = [p for p in client.get("/vet/planned-transfers", headers=headers["veterinarian"]).json()
                  if p["embryo_id"] == embryo_id]
    assert len(open_plans) == 1
    assert client.get(f"/embryos/{embryo_id}", headers=admin).json()["status"] == "Assigned"
    # Another recipient's transfer cannot take the reserved embryo.
    taken = new_transfer(client, headers, embryo_id=embryo_id, recipient_id=fresh_recipient(client, headers))
    assert taken.status_code == 409, taken.text
    assert "reserved for recipient" in taken.text


def test_fr4_7_exact_duplicate_is_refused(client, headers, sample):
    # Refused because the embryo is already in a transfer (BR4.2): every exact duplicate repeats its embryo. A repeated
    # ET number is refused by its unique key (409).
    used = sample["used"]
    response = new_transfer(client, headers, et_date=used["et_date"], embryo_id=used["embryo_id"],
                            recipient_id=used["recipient_id"])
    assert response.status_code in (409, 422)


def test_fr4_15_pregnant_recipient_is_refused(client, headers):
    """DEC-87: a Pregnant result holds the recipient for 300 days after the transfer, and the refusal names it."""
    recipient = fresh_recipient(client, headers)
    first = new_transfer(client, headers, et_date=str(TODAY - dt.timedelta(days=40)), recipient_id=recipient)
    assert first.status_code == 201, first.text
    check = client.post(f"/vet/transfers/{first.json()['transfer_id']}/pregnancy-checks", headers=headers["veterinarian"],
                        json={"check_date": str(TODAY - dt.timedelta(days=5)), "result": "Pregnant"})
    assert check.status_code == 201, check.text
    response = new_transfer(client, headers, recipient_id=recipient)
    assert response.status_code == 409 and "recorded pregnant" in response.json()["detail"]


def test_fr2_3_a_new_transfer_is_numbered_by_the_system(client, headers, sample):
    """DEC-178: a new transfer sent with no ET number takes the next one, the organization's last plus one."""
    response = new_transfer(client, headers, omit=("et_number",), recipient_id=fresh_recipient(client, headers))
    assert response.status_code == 201, response.text
    assert isinstance(response.json()["et_number"], int) and response.json()["et_number"] > 0


def test_fr4_28_future_date_is_refused(client, headers, sample):
    response = new_transfer(client, headers, et_date="2031-01-01", recipient_id=sample["other_recipient"])
    assert response.status_code == 422


def test_fr7_28_future_record_does_not_move_the_dashboard_window(client, headers, admin, sample):
    new_transfer(client, headers, et_date="2031-01-01", recipient_id=sample["other_recipient"])  # refused once FR4.28 holds
    window = client.get("/dashboard/kpis", headers=admin).json()
    assert window.get("date_to") is None or window["date_to"] <= str(TODAY)


@pytest.fixture(scope="module")
def transferred_embryo(client, headers, sample):
    batches = client.get("/ivf-batches/", headers=headers["embryologist"], params={"page_size": 1}).json()["items"]
    if not batches:
        pytest.skip("no IVF batch in this database")
    embryo = client.post("/embryos/", headers=headers["embryologist"], json={
        "ivf_batch_id": batches[0].get("ivf_batch_id") or batches[0].get("batch_id"), "stage": 7, "grade": 1,
        "fresh_or_frozen": "Fresh",
        "status": "Transferable"})
    assert embryo.status_code == 201, embryo.text
    embryo_id = embryo.json()["embryo_id"]
    # The imported batches are months old, so this fresh embryo is past day 9: saved only once confirmed (FR4.13).
    transfer = client.post("/transfers/", headers=headers["veterinarian"], params={"confirm_old_embryo": True}, json={
        "et_date": str(TODAY), "et_number": next_et_number(), "embryo_id": embryo_id,
        "recipient_id": fresh_recipient(client, headers)})
    assert transfer.status_code == 201, transfer.text
    return {"embryo_id": embryo_id, "transfer_id": transfer.json()["transfer_id"]}


def test_fr4_6_saving_a_transfer_marks_the_embryo_transferred(client, admin, transferred_embryo):
    embryo = client.get(f"/embryos/{transferred_embryo['embryo_id']}", headers=admin).json()
    assert embryo["status"] == "Transferred"


def test_fr4_9_short_gestation_calving_is_a_validation_error(client, headers, transferred_embryo):
    # The transfer is dated today, so a calving today is 0 days of gestation: refused for that, not for its date.
    response = client.post(f"/vet/transfers/{transferred_embryo['transfer_id']}/calving", headers=headers["veterinarian"],
                           json={"calving_date": str(TODAY), "outcome": "Live Birth"})
    assert response.status_code == 422 and "days after the transfer" in response.text, response.text


def test_fr4_9_transfer_page_survives_a_stored_calving(client, headers, transferred_embryo):
    response = client.get(f"/vet/transfers/{transferred_embryo['transfer_id']}/outcome-chain", headers=headers["veterinarian"])
    assert response.status_code == 200


def test_fr7_22_trends_survive_a_month_without_results(client, headers, transferred_embryo):
    """A transfer saved today has no result yet: its month is counted as awaiting and marked incomplete, not failed."""
    response = client.get("/analytics/trends", headers=headers["researcher"])
    assert response.status_code == 200, response.text
    this_month = next(r for r in response.json() if r["month"] == TODAY.strftime("%Y-%m"))
    assert this_month["n_awaiting"] >= 1 and this_month["incomplete"] is True
    if this_month["n_with_result"] == 0:
        assert this_month["pregnancy_rate"] is None
    dashboard = client.get("/dashboard/trends", headers=headers["veterinarian"],
                           params={"metric": "pregnancy_rate", "granularity": "month",
                                   "date_from": str(TODAY.replace(day=1)), "date_to": str(TODAY)})
    assert dashboard.status_code == 200, dashboard.text
    point = dashboard.json()["points"][-1]
    assert point["awaiting"] >= 1 and point["incomplete"] is True


def test_fr7_21_empty_period_shows_no_rate(client, admin):
    kpis = client.get("/dashboard/kpis", headers=admin, params={"date_from": "2019-01-01", "date_to": "2019-02-01"}).json()
    rates = [k["value"] for k in kpis["kpis"] if k["unit"] == "percent"]
    assert rates and all(value is None for value in rates)


def test_dr_1_cl_size_is_stored_to_a_hundredth_of_a_millimetre(client, headers, admin):
    """SRS DR-1, migration 020: while the column was NUMERIC(5,1), PostgreSQL stored 10.25 mm as 10.3 without an error.

    SQLite does not round, so only a check against PostgreSQL can show it. The imported ET 150 was recorded as 10.25.
    """
    imported = client.get("/transfers/", headers=admin, params={"et_number": 150}).json()["items"]
    assert [t["cl_measure_mm"] for t in imported] == ["10.25"]
    created = new_transfer(client, headers, recipient_id=fresh_recipient(client, headers), cl_measure_mm=10.25)
    assert created.status_code == 201, created.text
    transfer_id = created.json()["transfer_id"]
    assert client.get(f"/transfers/{transfer_id}", headers=headers["veterinarian"]).json()["cl_measure_mm"] == "10.25"
    refused = client.put(f"/transfers/{transfer_id}", headers=headers["veterinarian"], json={"cl_measure_mm": "10.255"})
    assert refused.status_code == 422 and "0.01 mm" in refused.text, refused.text


def test_fr4_9_an_outcome_without_a_date_is_kept_as_written(client, headers, admin):
    """Migration 022 (DEC-94): the register's undated losses and calvings are stored with no date, and none is
    estimated. ET 405 was written "Abort 152 days"."""
    imported = client.get("/transfers/", headers=admin, params={"et_number": 405}).json()["items"]
    chain = client.get(f"/vet/transfers/{imported[0]['transfer_id']}/outcome-chain", headers=headers["veterinarian"])
    assert chain.status_code == 200, chain.text
    calving = chain.json()["calving"]
    assert calving["calving_date"] is None and calving["date_basis"] == "not_recorded"
    assert calving["recorded_as"] == "Abort 152 days" and calving["gestation_days"] is None
    transfer = new_transfer(client, headers, et_date=str(TODAY - dt.timedelta(days=280)),
                            recipient_id=fresh_recipient(client, headers))
    assert transfer.status_code == 201, transfer.text
    undated = client.post(f"/vet/transfers/{transfer.json()['transfer_id']}/calving", headers=headers["veterinarian"],
                          json={"outcome": "Live Birth", "recorded_as": "Calved"})
    assert undated.status_code == 201, undated.text
    assert undated.json()["calving_date"] is None and undated.json()["date_basis"] == "not_recorded"


def test_fr2_51_clients_are_records_linked_from_their_transfers(client, headers, admin):
    """Migration 023 (DEC-94): the register's 35 clients are records; a transfer names its client, and only
    administrators read a client's contact details. ET 854 was done for Ghani Dairies (CL-GHANI)."""
    clients = client.get("/clients/", headers=headers["veterinarian"], params={"search": "CL-GHANI"}).json()["items"]
    assert len(clients) == 1 and clients[0]["transfers"] >= 1 and clients[0]["contact_phone"] is None
    imported = client.get("/transfers/", headers=admin, params={"et_number": 854}).json()["items"]
    assert [t["client_id"] for t in imported] == [clients[0]["client_id"]] and imported[0]["client_name"]
    total = client.get("/clients/", headers=admin, params={"page_size": 100}).json()["total"]
    assert total >= 35


def test_dec146_results_are_entered_and_corrected_on_one_page(client, headers, admin):
    """Owner, 25 November: each transfer with both checks as recorded; a change is a correction, kept with its reason."""
    vet = headers["veterinarian"]
    listed = client.get("/vet/results", headers=vet)
    assert listed.status_code == 200, listed.text[:200]
    rows = listed.json()
    total = client.get("/transfers/", headers=admin, params={"page_size": 1}).json()["total"]
    assert len(rows) == total
    for role in ("embryologist", "researcher", "viewer"):
        assert client.get("/vet/results", headers=headers[role]).status_code == 403, role
    row = next(r for r in rows if r["pc1_result"] == "Open" and r["pc1_date"] and not r["pc2_result"] and not r["lost_to_follow_up"])
    change = {"transfer_id": row["transfer_id"], "version": row["version"], "pc1_result": "Recheck"}
    unreasoned = client.post("/vet/results", headers=vet, json={"reason": "", "changes": [change]}).json()
    assert not unreasoned["saved"] and "Give the reason" in unreasoned["refused"][0]["message"]  # a recorded one needs a reason
    stale = client.post("/vet/results", headers=vet, json={"reason": "QA live check", "changes": [{**change, "version": row["version"] + 5}]}).json()
    assert not stale["saved"] and "Changed by" in stale["refused"][0]["message"]
    early = client.post("/vet/results", headers=vet, json={"reason": "QA live check", "changes": [{**change, "pc1_date": "2001-01-01"}]}).json()
    assert not early["saved"] and "before its transfer" in early["refused"][0]["message"]
    saved = client.post("/vet/results", headers=vet, json={"reason": "QA live check", "changes": [change]}).json()
    assert saved == {"saved": [row["transfer_id"]], "refused": []}
    now = client.get(f"/transfers/{row['transfer_id']}", headers=vet).json()
    assert now["pc1_result"] == "Recheck"
    kept = client.get("/corrections/", headers=vet, params={"transfer_id": row["transfer_id"]}).json()
    kept = kept["items"] if isinstance(kept, dict) else kept
    assert any(c["old_value"] == "Open" and c["new_value"] == "Recheck" and c["reason"] == "QA live check" for c in kept), kept[:3]
    back = client.post("/vet/results", headers=vet, json={"reason": "QA live check: put back", "changes": [
        {"transfer_id": row["transfer_id"], "pc1_result": "Open"}]}).json()
    assert back["saved"] == [row["transfer_id"]], back
