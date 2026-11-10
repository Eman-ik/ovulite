"""Transfer rules and the figures that depend on them, checked live (SRS Module 4, FR2.3, FR7.22, FR7.28).

These checks write transfers into the QA copy. They run in file order: the later ones rely on the records the earlier
ones leave behind (a future-dated transfer, a month with transfers but no result).
"""
import datetime as dt

import pytest

from tests.e2e.helpers import known_gap

pytestmark = pytest.mark.e2e
TODAY = dt.date.today()


@pytest.fixture(scope="module")
def sample(transfers):
    used = next(t for t in transfers if t.get("embryo_id") and t.get("recipient_id"))
    other = next(t["recipient_id"] for t in transfers if t.get("recipient_id") and t["recipient_id"] != used["recipient_id"])
    pregnant = next((t for t in transfers if (t.get("pc1_result") or "").lower() == "pregnant"), None)
    return {"used": used, "other_recipient": other, "pregnant": pregnant}


def new_transfer(client, headers, **fields):
    return client.post("/transfers/", headers=headers["veterinarian"], json={"et_date": str(TODAY), **fields})


def test_fr4_13_check_before_transfer_is_refused(client, headers, sample):
    response = new_transfer(client, headers, et_date="2026-06-01", recipient_id=sample["other_recipient"],
                            pc1_date="2026-05-01", pc1_result="Pregnant")
    assert response.status_code == 422


def test_fr4_2_used_embryo_is_refused(client, headers, sample):
    response = new_transfer(client, headers, embryo_id=sample["used"]["embryo_id"], recipient_id=sample["other_recipient"])
    assert response.status_code in (409, 422)


def test_fr4_7_exact_duplicate_is_refused(client, headers, sample):
    # Refused because the embryo is already in a transfer (BR4.2): every exact duplicate repeats its embryo. A repeated
    # ET number is refused by its unique key (409).
    used = sample["used"]
    response = new_transfer(client, headers, et_date=used["et_date"], embryo_id=used["embryo_id"],
                            recipient_id=used["recipient_id"])
    assert response.status_code in (409, 422)


@known_gap("FR4.15", "2.2")
def test_fr4_15_pregnant_recipient_is_refused(client, headers, sample):
    if not sample["pregnant"]:
        pytest.skip("no transfer recorded Pregnant in this database")
    response = new_transfer(client, headers, recipient_id=sample["pregnant"]["recipient_id"])
    assert response.status_code in (409, 422)


@known_gap("FR2.3", "2.2")
def test_fr2_3_et_number_is_required(client, headers, sample):
    response = new_transfer(client, headers, recipient_id=sample["other_recipient"])
    assert response.status_code == 422


@known_gap("FR4.28", "2.2")
def test_fr4_28_future_date_is_refused(client, headers, sample):
    response = new_transfer(client, headers, et_date="2031-01-01", recipient_id=sample["other_recipient"])
    assert response.status_code == 422


@known_gap("FR7.28", "2.2")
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
    transfer = new_transfer(client, headers, embryo_id=embryo_id, recipient_id=sample["other_recipient"])
    assert transfer.status_code == 201, transfer.text
    return {"embryo_id": embryo_id, "transfer_id": transfer.json()["transfer_id"]}


@known_gap("FR4.6", "2.2")
def test_fr4_6_saving_a_transfer_marks_the_embryo_transferred(client, admin, transferred_embryo):
    embryo = client.get(f"/embryos/{transferred_embryo['embryo_id']}", headers=admin).json()
    assert embryo["status"] == "Transferred"


@known_gap("FR4.9", "2.2")
def test_fr4_9_short_gestation_calving_is_a_validation_error(client, headers, transferred_embryo):
    response = client.post(f"/vet/transfers/{transferred_embryo['transfer_id']}/calving", headers=headers["veterinarian"],
                           json={"calving_date": str(TODAY + dt.timedelta(days=100)), "outcome": "Live Birth"})
    assert response.status_code == 422


@known_gap("FR4.9", "2.2")
def test_fr4_9_transfer_page_survives_a_stored_calving(client, headers, transferred_embryo):
    response = client.get(f"/vet/transfers/{transferred_embryo['transfer_id']}/outcome-chain", headers=headers["veterinarian"])
    assert response.status_code == 200


@known_gap("FR7.22", "2.3")
def test_fr7_22_trends_survive_a_month_without_results(client, headers, transferred_embryo):
    assert client.get("/analytics/trends", headers=headers["researcher"]).status_code == 200


def test_fr7_21_empty_period_shows_no_rate(client, admin):
    kpis = client.get("/dashboard/kpis", headers=admin, params={"date_from": "2019-01-01", "date_to": "2019-02-01"}).json()
    # model_auc describes the model, not the period, so it keeps its value
    rates = [k["value"] for k in kpis["kpis"] if k["unit"] == "percent" and k["key"] != "model_auc"]
    assert rates and all(value is None for value in rates)
