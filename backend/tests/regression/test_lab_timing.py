"""SRS FR3.14 (the Must gaps, step 20b): implausible timing is flagged, never refused.

A look whose day does not fit its IVF date, a frozen embryo transferred too soon after its OPU to have been frozen,
and an IVM incubation outside its usual range are each saved as entered and carry a flag naming what does not fit,
on the answer to the save and on every read. Correcting the record clears the flag: nothing is stored. Before: no
check at all, and 30 imported transfers of "frozen" embryos 9 days after their OPU passed unnoticed.
"""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.services import lab_timing
from tests.et_numbers import next_et_number

TODAY = date.today()
REASON = {"reason": "the date was misread"}


def _ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


# ── The three checks ─────────────────────────────────────────────────────────

def test_fr3_14_a_look_fits_its_day_counted_from_the_ivf_date():
    ivf = date(2026, 3, 3)
    assert lab_timing.look_day(7, date(2026, 3, 10), ivf) is None
    assert lab_timing.look_day(0, ivf, ivf) is None
    flag = lab_timing.look_day(7, date(2026, 3, 8), ivf)
    assert flag and "Recorded as day 7" in flag and "5 days after" in flag and "FR3.14" in flag
    assert "1 day before" in lab_timing.look_day(2, date(2026, 3, 2), ivf)
    assert lab_timing.look_day(7, date(2026, 3, 8), None) is None  # no IVF date: nothing to compare


def test_fr3_14_a_frozen_embryo_cannot_be_transferred_before_it_could_be_frozen():
    opu = date(2026, 3, 1)
    flag = lab_timing.frozen_too_soon("Frozen", opu, opu + timedelta(days=9))
    assert flag and "recorded as frozen" in flag and "9 days after" in flag
    assert lab_timing.frozen_too_soon("frozen", opu, opu + timedelta(days=8))
    assert lab_timing.frozen_too_soon("Frozen", opu, opu + timedelta(days=lab_timing.FROZEN_MIN_DAYS_AFTER_OPU)) is None
    assert lab_timing.frozen_too_soon("Fresh", opu, opu + timedelta(days=8)) is None
    assert lab_timing.frozen_too_soon("Frozen", None, opu) is None
    assert lab_timing.frozen_too_soon(None, opu, opu) is None


def test_fr3_14_a_transfer_takes_the_opu_date_from_the_embryo_or_its_session():
    opu = date(2026, 3, 1)
    session = SimpleNamespace(opu_date=opu)
    from_session = SimpleNamespace(embryo=SimpleNamespace(fresh_or_frozen="Frozen", opu_date=None, opu_session=session),
                                   et_date=opu + timedelta(days=9))
    assert len(lab_timing.transfer_flags(from_session)) == 1
    assert lab_timing.transfer_flags(SimpleNamespace(embryo=None, et_date=opu)) == []


@pytest.mark.parametrize("hours,flagged", [(None, False), (Decimal("18"), False), (Decimal("23.5"), False),
                                           (Decimal("30"), False), (Decimal("17.75"), True), (Decimal("12"), True),
                                           (Decimal("30.25"), True), (48, True)])
def test_fr3_14_an_ivm_incubation_stays_in_its_usual_range(hours, flagged):
    assert bool(lab_timing.ivm_duration(hours)) is flagged
    if flagged:
        assert "outside the usual 18 to 30 hours" in lab_timing.ivm_duration(hours)


# ── On the records, through the API ──────────────────────────────────────────

@pytest.fixture
def batch(client, auth_headers):
    h = auth_headers
    donor = _ok(client.post("/donors/", json={"tag_id": "TIME-D1"}, headers=h), 201)["donor_id"]
    opu = _ok(client.post("/opu-sessions/", json={"donor_id": donor, "opu_date": "2026-03-02"}, headers=h), 201)["opu_id"]
    ivm = _ok(client.post(f"/lab/opu-sessions/{opu}/ivm-batches", json={"ivm_date": "2026-03-02"}, headers=h), 201)
    ivf = _ok(client.post("/ivf-batches/", json={"opu_id": opu, "ivm_batch_id": ivm["ivm_batch_id"],
                                                 "ivf_date": "2026-03-03"}, headers=h), 201)
    embryo = _ok(client.post(f"/lab/ivf-batches/{ivf['ivf_batch_id']}/embryos",
                             json={"embryos": [{"stage": 7, "grade": 1}]}, headers=h), 201)[0]
    return {"opu": opu, "embryo": embryo["embryo_id"]}


def test_fr3_14_a_look_on_the_wrong_day_is_saved_and_flagged_until_corrected(client, auth_headers, batch):
    h, embryo = auth_headers, batch["embryo"]
    look = _ok(client.post(f"/lab/embryos/{embryo}/observations",
                           json={"observation_date": "2026-03-08", "day_number": 7, "stage": 6}, headers=h), 201)
    assert len(look["timing_flags"]) == 1 and "5 days after" in look["timing_flags"][0]
    shown = _ok(client.get(f"/lab/embryos/{embryo}/timeline", headers=h))["observations"]
    assert shown[0]["timing_flags"] == look["timing_flags"]
    fixed = _ok(client.patch(f"/lab/observations/{look['observation_id']}", json={"observation_date": "2026-03-10"},
                             params={**REASON, "version": look["version"]}, headers=h))
    assert fixed["timing_flags"] == []
    right = _ok(client.post(f"/lab/embryos/{embryo}/observations",
                            json={"observation_date": "2026-03-11", "day_number": 8, "stage": 8}, headers=h), 201)
    assert right["timing_flags"] == []


def test_fr3_14_an_ivm_incubation_outside_its_range_is_saved_and_flagged(client, auth_headers, batch):
    h, opu = auth_headers, batch["opu"]
    short = _ok(client.post(f"/lab/opu-sessions/{opu}/ivm-batches",
                            json={"ivm_date": "2026-03-02", "incubation_hours": 12}, headers=h), 201)
    assert len(short["timing_flags"]) == 1 and "12 hours" in short["timing_flags"][0]
    listed = _ok(client.get(f"/lab/opu-sessions/{opu}/processing", headers=h))["ivm_batches"]
    assert [b["timing_flags"] for b in listed if b["ivm_batch_id"] == short["ivm_batch_id"]] == [short["timing_flags"]]
    usual = _ok(client.patch(f"/lab/ivm-batches/{short['ivm_batch_id']}", json={"incubation_hours": 23},
                             params={"version": short["version"]}, headers=h))
    assert usual["timing_flags"] == []


def _thawed(client, h, days_after_opu: int) -> int:
    """A frozen embryo from an OPU `days_after_opu` days ago, frozen and thawed since, ready to transfer today."""
    embryo = _ok(client.post("/embryos/", headers=h, json={"origin": "Brought in",
                                                           "stage": 7, "grade": 1, "fresh_or_frozen": "Frozen", "status": "Frozen",
                                                           "opu_date": (TODAY - timedelta(days=days_after_opu)).isoformat(),
                                                           "freezing_date": (TODAY - timedelta(days=2)).isoformat()}), 201)["embryo_id"]
    _ok(client.post(f"/embryos/{embryo}/thaw", headers=h, json={
        "thawed_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(), "survived": True}), 201)
    return embryo


def _transfer(client, h, embryo):
    recipient = _ok(client.post("/recipients/", headers=h, json={"tag_id": f"TIME-{next_et_number()}"}), 201)
    return _ok(client.post("/transfers/", headers=h, json={
        "et_number": next_et_number(), "et_date": TODAY.isoformat(), "recipient_id": recipient["recipient_id"],
        "embryo_id": embryo}), 201)


def test_fr3_14_a_frozen_embryo_transferred_too_soon_is_saved_and_flagged(client, auth_headers):
    h = auth_headers
    soon = _transfer(client, h, _thawed(client, h, 9))
    assert len(soon["timing_flags"]) == 1 and "recorded as frozen" in soon["timing_flags"][0]
    later = _transfer(client, h, _thawed(client, h, lab_timing.FROZEN_MIN_DAYS_AFTER_OPU))
    assert later["timing_flags"] == []

    read = _ok(client.get(f"/transfers/{soon['transfer_id']}", headers=h))
    assert read["timing_flags"] == soon["timing_flags"]
    edited = _ok(client.put(f"/transfers/{soon['transfer_id']}", json={"assistant_name": "checked again"},
                            params={"version": read["version"]}, headers=h))
    assert edited["timing_flags"] == soon["timing_flags"]  # an edit is saved, and still flagged
    for issues in ("timing", "any"):
        listed = _ok(client.get("/transfers/", params={"issues": issues, "page_size": 100}, headers=h))["items"]
        ids = {t["transfer_id"] for t in listed}
        assert soon["transfer_id"] in ids and later["transfer_id"] not in ids, issues
    everything = _ok(client.get("/transfers/", params={"page_size": 100}, headers=h))["items"]
    assert [t["timing_flags"] for t in everything if t["transfer_id"] == soon["transfer_id"]] == [soon["timing_flags"]]
