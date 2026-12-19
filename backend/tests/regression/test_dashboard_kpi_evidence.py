"""Regression: dashboard rates that claimed more than their records support (SRS FR7.7, FR7.8, FR7.22; PLAN 2.3).

Found 12 November in a browser check: with one transfer with a result, the pregnancy-rate card read 100% and
"What Changed" said the rate "improved by 69.2 percentage points". The lab rates summed the oocytes of batches whose
next count was not recorded yet as if none had matured, cleaved or become blastocysts, and the alerts compared
30-day periods with 10 results each, or counted batches still in culture as failures.
"""
from datetime import date, timedelta

from app.models import Donor, ETTransfer, IVFBatch, OPUSession

TODAY = date.today()
JUNE = {"date_from": "2025-06-01", "date_to": "2025-06-30"}   # its previous period is 2 to 31 May 2025


def _transfers(db_session, org_id, on: date, results: list):
    for result in results:
        db_session.add(ETTransfer(organization_id=org_id, et_date=on, pc1_result=result))
    db_session.flush()


def _batches(db_session, org_id, rows):
    donor = Donor(organization_id=org_id, tag_id=f"KPI-DONOR-{len(rows)}-{rows[0][0].isoformat()}")
    db_session.add(donor)
    db_session.flush()
    opu = OPUSession(organization_id=org_id, donor_id=donor.donor_id, opu_date=rows[0][0])
    db_session.add(opu)
    db_session.flush()
    for ivf_date, fields in rows:
        db_session.add(IVFBatch(organization_id=org_id, opu_id=opu.opu_id, ivf_date=ivf_date, **fields))
    db_session.flush()


def _kpi(client, headers, key, params=JUNE):
    response = client.get("/dashboard/kpis", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return next(k for k in response.json()["kpis"] if k["key"] == key)


def test_a_rate_from_one_result_is_low_evidence_and_not_compared(client, auth_headers, db_session, admin_org_id):
    _transfers(db_session, admin_org_id, date(2025, 5, 15), ["Pregnant"] * 8 + ["Open"] * 22)
    _transfers(db_session, admin_org_id, date(2025, 6, 15), ["Pregnant", None, None])
    kpi = _kpi(client, auth_headers, "pregnancy_rate")
    assert (kpi["value"], kpi["n"], kpi["awaiting"]) == (100.0, 1, 2)
    assert "low evidence" in kpi["detail"] and kpi["delta_pct"] is None and kpi["delta_direction"] is None
    assert kpi["comparison_label"] == "too few results to compare with the previous period"


def test_a_change_is_called_clear_only_when_it_is(client, auth_headers, db_session, admin_org_id):
    # 15 of 30 against 13 of 30: 6.7 points, well within chance.
    _transfers(db_session, admin_org_id, date(2025, 5, 15), ["Pregnant"] * 13 + ["Open"] * 17)
    _transfers(db_session, admin_org_id, date(2025, 6, 15), ["Pregnant"] * 15 + ["Open"] * 15)
    kpi = _kpi(client, auth_headers, "pregnancy_rate")
    assert (kpi["delta_pct"], kpi["delta_clear"]) == (6.7, False)
    assert "low evidence" not in kpi["detail"]


def test_a_large_change_with_enough_results_is_clear(client, auth_headers, db_session, admin_org_id):
    _transfers(db_session, admin_org_id, date(2025, 5, 15), ["Pregnant"] * 5 + ["Open"] * 25)
    _transfers(db_session, admin_org_id, date(2025, 6, 15), ["Pregnant"] * 25 + ["Open"] * 5)
    kpi = _kpi(client, auth_headers, "pregnancy_rate")
    # The change is the difference of the rates as shown, 83.3 - 16.7, so the card's numbers add up.
    assert (kpi["value"], kpi["delta_pct"], kpi["delta_direction"], kpi["delta_clear"]) == (83.3, 66.6, "up", True)


def test_lab_rates_leave_batches_not_counted_yet_out(client, auth_headers, db_session, admin_org_id):
    _batches(db_session, admin_org_id, [(date(2025, 6, 10), {"oocytes_used": 10, "mature_oocytes": 8}),
                                        (date(2025, 6, 11), {"oocytes_used": 10})])
    kpi = _kpi(client, auth_headers, "maturation_rate")
    assert kpi["value"] == 80.0, kpi
    points = [p["value"] for p in kpi["sparkline"] if p["value"] is not None]
    assert points and all(v == 80.0 for v in points), kpi["sparkline"]


def _alerts(client, headers):
    response = client.get("/dashboard/alerts", headers=headers)
    assert response.status_code == 200, response.text
    return [a["title"] for a in response.json()["alerts"]]


def test_a_drop_on_ten_results_each_raises_no_alert(client, auth_headers, db_session, admin_org_id):
    _transfers(db_session, admin_org_id, TODAY - timedelta(days=45), ["Pregnant"] * 5 + ["Open"] * 5)
    _transfers(db_session, admin_org_id, TODAY - timedelta(days=10), ["Pregnant"] * 2 + ["Open"] * 8)
    assert not any("pregnancy rate" in title for title in _alerts(client, auth_headers))


def test_a_clear_drop_on_enough_results_raises_the_alert(client, auth_headers, db_session, admin_org_id):
    _transfers(db_session, admin_org_id, TODAY - timedelta(days=45), ["Pregnant"] * 24 + ["Open"] * 16)
    _transfers(db_session, admin_org_id, TODAY - timedelta(days=10), ["Pregnant"] * 8 + ["Open"] * 32)
    assert "PC1 pregnancy rate has dropped sharply" in _alerts(client, auth_headers)


def test_batches_in_culture_do_not_read_as_a_blastocyst_decline(client, auth_headers, db_session, admin_org_id):
    _batches(db_session, admin_org_id, [
        (TODAY - timedelta(days=45), {"cleaved_embryos": 30, "blastocysts": 12}),
        (TODAY - timedelta(days=20), {"cleaved_embryos": 30, "blastocysts": 12}),
        (TODAY - timedelta(days=2), {"cleaved_embryos": 30}),   # still in culture
    ])
    assert "Blastocyst conversion is declining" not in _alerts(client, auth_headers)
