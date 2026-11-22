"""Regression: the transfer rules of PLAN step 2.2, which QA on 1 November 2026 found missing.

FR4.6: a transferred embryo stayed Transferable. FR4.15: a recipient recorded Pregnant was given another embryo.
FR4.28: a transfer dated 2031 was accepted. FR7.28: that one record moved the dashboard's default window into 2031
(audit F-03). FR4.9: a calving 100 days after its transfer gave 500, and every later read of the transfer failed
(audit F-01). FR4.15 follows the owner's decision of 12 November (DEC-87): a Pregnant result holds the recipient for
300 days after the transfer; after that the transfer is accepted with a notice.
"""
from datetime import date, timedelta

from app.models.calving_record import CalvingRecord
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.services.recipient_availability import GESTATION_HOLD_DAYS
from tests.et_numbers import next_et_number

TODAY = date.today()


def _days_ago(n: int) -> str:
    return (TODAY - timedelta(days=n)).isoformat()


def _recipient(client, h):
    r = client.post("/recipients/", headers=h, json={"tag_id": f"RULES-{next_et_number()}"})
    assert r.status_code == 201, r.text
    return r.json()["recipient_id"]


def _transfer(client, h, recipient_id, on=None, expected=201, **fields):
    body = {"et_number": next_et_number(), "et_date": on or TODAY.isoformat(), "recipient_id": recipient_id, **fields}
    r = client.post("/transfers/", headers=h, json=body)
    assert r.status_code == expected, r.text
    return r.json()


def _check(client, h, transfer_id, result, on=None):
    r = client.post(f"/vet/transfers/{transfer_id}/pregnancy-checks", headers=h,
                    json={"check_date": on or TODAY.isoformat(), "result": result})
    assert r.status_code == 201, r.text


def _embryo(client, h):
    r = client.post("/embryos/", headers=h, json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Transferable"})
    assert r.status_code == 201, r.text
    return r.json()["embryo_id"]


# ── FR2.3 ────────────────────────────────────────────────────────────────

def test_an_et_number_cannot_be_removed_by_an_edit(client, auth_headers):
    tr = _transfer(client, auth_headers, _recipient(client, auth_headers))
    cleared = client.put(f"/transfers/{tr['transfer_id']}", headers=auth_headers, json={"et_number": None})
    assert cleared.status_code == 422 and "cannot be removed" in cleared.text, cleared.text
    kept = client.get(f"/transfers/{tr['transfer_id']}", headers=auth_headers).json()
    assert kept["et_number"] == tr["et_number"]


# ── FR4.6 ────────────────────────────────────────────────────────────────

def test_saving_a_transfer_marks_its_embryo_transferred(client, auth_headers, db_session):
    embryo = _embryo(client, auth_headers)
    _transfer(client, auth_headers, _recipient(client, auth_headers), embryo_id=embryo)
    db_session.expire_all()
    assert db_session.get(Embryo, embryo).status == "Transferred"


def test_moving_a_transfer_to_another_embryo_frees_the_first(client, auth_headers, db_session):
    first, second = _embryo(client, auth_headers), _embryo(client, auth_headers)
    tr = _transfer(client, auth_headers, _recipient(client, auth_headers), embryo_id=first)
    # A recorded embryo link changes only with a reason (FR2.46, migration 027).
    assert client.put(f"/transfers/{tr['transfer_id']}", headers=auth_headers, json={"embryo_id": second},
                      params={"reason": "the straw was misread"}).status_code == 200
    db_session.expire_all()
    assert (db_session.get(Embryo, first).status, db_session.get(Embryo, second).status) == ("Transferable", "Transferred")


def test_voiding_a_transfer_frees_its_embryo_as_it_was(client, auth_headers, db_session):
    """A fresh embryo goes back to Transferable, a thawed one to Thawed, never Frozen again: the transfer was undone
    (voided, FR2.47). A frozen embryo is transferred only after its thaw (BR3.20, migration 029)."""
    fresh = _embryo(client, auth_headers)
    frozen = client.post("/embryos/", headers=auth_headers,
                         json={"origin": "Brought in", "stage": 7, "grade": 1, "fresh_or_frozen": "Frozen", "status": "Transferable"}).json()["embryo_id"]
    thawed = client.post(f"/embryos/{frozen}/thaw", headers=auth_headers,
                         json={"thawed_at": (TODAY - timedelta(days=1)).isoformat() + "T08:00:00+00:00", "survived": True})
    assert thawed.status_code == 201, thawed.text
    for embryo in (fresh, frozen):
        tr = _transfer(client, auth_headers, _recipient(client, auth_headers), embryo_id=embryo)
        assert client.delete(f"/transfers/{tr['transfer_id']}", headers=auth_headers,
                             params={"reason": "entered in error"}).status_code == 204
    db_session.expire_all()
    assert (db_session.get(Embryo, fresh).status, db_session.get(Embryo, frozen).status) == ("Transferable", "Thawed")


# ── FR4.15, DEC-87 ───────────────────────────────────────────────────────

def test_a_recipient_awaiting_a_check_is_refused_and_told_why(client, auth_headers):
    rcp = _recipient(client, auth_headers)
    first = _transfer(client, auth_headers, rcp, on=_days_ago(10))
    refused = _transfer(client, auth_headers, rcp, expected=409)
    assert "awaiting a pregnancy check" in refused["detail"] and f"ET {first['et_number']}" in refused["detail"]


def test_a_recipient_pregnant_within_the_hold_is_refused_for_a_transfer_and_a_protocol(client, auth_headers):
    rcp = _recipient(client, auth_headers)
    first = _transfer(client, auth_headers, rcp, on=_days_ago(60))
    _check(client, auth_headers, first["transfer_id"], "Pregnant", on=_days_ago(30))
    refused = _transfer(client, auth_headers, rcp, expected=409)
    assert "recorded pregnant" in refused["detail"] and f"ET {first['et_number']}" in refused["detail"]

    protocol = client.post("/protocols/", headers=auth_headers, json={"name": f"P-{next_et_number()}"})
    assert protocol.status_code == 201, protocol.text
    enrol = client.post("/vet/enrollments", headers=auth_headers,
                        json={"recipient_id": rcp, "protocol_id": protocol.json()["protocol_id"], "start_date": TODAY.isoformat()})
    assert enrol.status_code == 409 and "recorded pregnant" in enrol.text, enrol.text


def test_after_the_hold_a_pregnancy_without_outcome_gives_a_notice_not_a_refusal(client, auth_headers):
    rcp = _recipient(client, auth_headers)
    first = _transfer(client, auth_headers, rcp, on=_days_ago(GESTATION_HOLD_DAYS + 20))
    _check(client, auth_headers, first["transfer_id"], "Pregnant", on=_days_ago(GESTATION_HOLD_DAYS - 10))
    accepted = _transfer(client, auth_headers, rcp)
    assert len(accepted["notices"]) == 1 and "no calving or loss" in accepted["notices"][0]


def test_open_lost_and_calved_free_the_recipient(client, auth_headers):
    open_rcp, lost_rcp, calved_rcp = (_recipient(client, auth_headers) for _ in range(3))
    _check(client, auth_headers, _transfer(client, auth_headers, open_rcp, on=_days_ago(40))["transfer_id"], "Open", on=_days_ago(10))
    _check(client, auth_headers, _transfer(client, auth_headers, lost_rcp, on=_days_ago(90))["transfer_id"], "Lost", on=_days_ago(5))
    calved = _transfer(client, auth_headers, calved_rcp, on=_days_ago(285))
    _check(client, auth_headers, calved["transfer_id"], "Pregnant", on=_days_ago(250))
    r = client.post(f"/vet/transfers/{calved['transfer_id']}/calving", headers=auth_headers,
                    json={"calving_date": _days_ago(2), "outcome": "Live Birth"})
    assert r.status_code == 201, r.text
    for rcp in (open_rcp, lost_rcp, calved_rcp):
        assert _transfer(client, auth_headers, rcp)["notices"] == []


def test_a_back_dated_transfer_is_judged_on_its_own_date(client, auth_headers):
    """An entry dated before the recipient's pending transfer is history, not a second embryo now."""
    rcp = _recipient(client, auth_headers)
    _transfer(client, auth_headers, rcp, on=_days_ago(10))
    _transfer(client, auth_headers, rcp, on=_days_ago(200))


def test_moving_a_transfer_to_an_unavailable_recipient_is_refused(client, auth_headers):
    busy, free = _recipient(client, auth_headers), _recipient(client, auth_headers)
    _transfer(client, auth_headers, busy, on=_days_ago(10))
    tr = _transfer(client, auth_headers, free)
    moved = client.put(f"/transfers/{tr['transfer_id']}", headers=auth_headers, json={"recipient_id": busy})
    assert moved.status_code == 409, moved.text


# ── FR4.28, FR4.9, FR7.28 ────────────────────────────────────────────────

def test_check_and_calving_dates_cannot_be_in_the_future(client, auth_headers):
    tr = _transfer(client, auth_headers, _recipient(client, auth_headers), on=_days_ago(290))
    # Worked out when the test runs, not when the file loads: a full run that crossed midnight on 13 November made
    # the load-time "tomorrow" today, and the check was rightly accepted.
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    check = client.post(f"/vet/transfers/{tr['transfer_id']}/pregnancy-checks", headers=auth_headers,
                        json={"check_date": tomorrow, "result": "Pregnant"})
    calving = client.post(f"/vet/transfers/{tr['transfer_id']}/calving", headers=auth_headers,
                          json={"calving_date": tomorrow, "outcome": "Live Birth"})
    assert (check.status_code, calving.status_code) == (422, 422)
    assert "future" in check.text and "future" in calving.text


def test_a_check_or_loss_cannot_be_dated_before_its_transfer(client, auth_headers):
    """SRS FR4.13 and BR4.9. The check used to be saved, and copied onto pc1, which then broke the transfer's own rule."""
    tr = _transfer(client, auth_headers, _recipient(client, auth_headers), on=_days_ago(40))
    url = f"/vet/transfers/{tr['transfer_id']}/pregnancy-checks"
    for result in ("Pregnant", "Lost"):
        early = client.post(url, headers=auth_headers, json={"check_date": _days_ago(41), "result": result})
        assert early.status_code == 422 and "before its transfer" in early.text, early.text
    _check(client, auth_headers, tr["transfer_id"], "Open", on=_days_ago(5))
    check_id = client.get(url, headers=auth_headers).json()[0]["check_id"]
    moved = client.patch(f"/vet/pregnancy-checks/{check_id}", headers=auth_headers, json={"check_date": _days_ago(41)})
    assert moved.status_code == 422, moved.text
    assert client.get(f"/transfers/{tr['transfer_id']}", headers=auth_headers).json()["data_issues"] == []


def test_a_calving_too_early_or_before_the_transfer_is_a_validation_error(client, auth_headers):
    tr = _transfer(client, auth_headers, _recipient(client, auth_headers), on=_days_ago(100))
    early = client.post(f"/vet/transfers/{tr['transfer_id']}/calving", headers=auth_headers,
                        json={"calving_date": TODAY.isoformat(), "outcome": "Live Birth"})
    before = client.post(f"/vet/transfers/{tr['transfer_id']}/calving", headers=auth_headers,
                         json={"calving_date": _days_ago(101), "outcome": "Live Birth"})
    assert early.status_code == 422 and "100 days after the transfer" in early.text, early.text
    assert before.status_code == 422 and "before its transfer" in before.text, before.text


def test_editing_a_calving_follows_the_same_rules(client, auth_headers):
    tr = _transfer(client, auth_headers, _recipient(client, auth_headers), on=_days_ago(290))
    url = f"/vet/transfers/{tr['transfer_id']}/calving"
    created = client.post(url, headers=auth_headers, json={"calving_date": _days_ago(10), "outcome": "Live Birth"})
    assert created.status_code == 201 and created.json()["gestation_days"] == 280, created.text
    calving = f"/vet/calving/{created.json()['calving_id']}"
    # With a reason, as a correction of a recorded date needs one (FR2.46): the refusals are the date rules'.
    why = {"reason": "the date was misread"}
    before = client.patch(calving, headers=auth_headers, json={"calving_date": _days_ago(291)}, params=why)
    early = client.patch(calving, headers=auth_headers, json={"calving_date": _days_ago(190)}, params=why)
    assert (before.status_code, early.status_code) == (422, 422), (before.text, early.text)
    assert "correction_reason_required" not in before.text + early.text
    moved = client.patch(calving, headers=auth_headers, json={"calving_date": _days_ago(5)}, params=why)
    assert moved.status_code == 200 and moved.json()["gestation_days"] == 285, moved.text


def test_a_stored_implausible_calving_does_not_break_the_transfer_page(client, auth_headers, db_session, admin_org_id):
    """A calving stored before the rules (100 days) is read back, so the outcome page keeps working."""
    tr = _transfer(client, auth_headers, _recipient(client, auth_headers), on=_days_ago(100))
    db_session.add(CalvingRecord(transfer_id=tr["transfer_id"], organization_id=admin_org_id,
                                 calving_date=TODAY, outcome="Live Birth", gestation_days=100))
    db_session.commit()
    chain = client.get(f"/vet/transfers/{tr['transfer_id']}/outcome-chain", headers=auth_headers)
    assert chain.status_code == 200, chain.text
    assert chain.json()["calving"]["gestation_days"] == 100


def test_a_stored_future_transfer_does_not_move_the_dashboard_window(client, auth_headers, db_session, admin_org_id):
    _transfer(client, auth_headers, _recipient(client, auth_headers), on=_days_ago(3))
    db_session.add(ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=date(2031, 1, 1)))
    db_session.commit()
    window = client.get("/dashboard/kpis", headers=auth_headers).json()
    assert window["date_to"] <= TODAY.isoformat()
