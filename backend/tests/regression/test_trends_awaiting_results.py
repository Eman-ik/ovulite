"""Regression: trends over months whose transfers have no result yet (SRS FR7.21, FR7.22; PLAN step 2.3).

QA on 1 November: /analytics/trends failed (400) for every role once a month had transfers but no result, because
that month's rate was empty and the response required a number. The dashboard's lab trends counted a batch whose
count was not recorded yet as zero, and nothing marked the latest periods as incomplete, so recent months looked like
failures. Now a transfer or batch without its outcome is counted as awaiting and left out of the rate, a rate with
nothing to count is null, and a period is incomplete while a recent record may still get its outcome.
"""
from datetime import date, timedelta

import pytest

from app.models import Donor, Embryo, ETTransfer, IVFBatch, OPUSession
from app.services import analytics_data
from app.services.trend_periods import LAB_RESULTS_ARRIVE_WITHIN_DAYS, PC1_RESULTS_ARRIVE_WITHIN_DAYS

TODAY = date.today()
SETTLED = date(2025, 3, 10)        # long past the 60-day window: one pregnant, one open, one with no result
NO_RESULTS = date(2025, 5, 12)     # also long past it: two transfers, neither with a result
RECENT = TODAY - timedelta(days=10)  # inside the window: two transfers awaiting their first check
DONOR = "DONOR-TRENDS"


def month(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


@pytest.fixture
def programme(db_session, admin_org_id):
    analytics_data._cache.clear()
    donor = Donor(organization_id=admin_org_id, tag_id=DONOR, breed="Test breed")
    db_session.add(donor)
    db_session.flush()
    for et_date, result in [(SETTLED, "Pregnant"), (SETTLED, "Open"), (SETTLED, None),
                            (NO_RESULTS, None), (NO_RESULTS, "Recheck"), (RECENT, None), (RECENT, None)]:
        embryo = Embryo(organization_id=admin_org_id, donor_id=donor.donor_id, fresh_or_frozen="Fresh")
        db_session.add(embryo)
        db_session.flush()
        db_session.add(ETTransfer(organization_id=admin_org_id, embryo_id=embryo.embryo_id, et_date=et_date,
                                  pc1_result=result, cl_measure_mm=18))
    db_session.flush()
    yield donor
    analytics_data._cache.clear()


def test_analytics_trends_keep_working_and_count_awaiting_transfers(client, auth_headers, programme):
    response = client.get("/analytics/trends", headers=auth_headers)
    assert response.status_code == 200, response.text
    rows = {r["month"]: r for r in response.json()}
    fields = ("n_transfers", "n_with_result", "n_pregnant", "n_awaiting", "pregnancy_rate", "incomplete")
    assert tuple(rows[month(SETTLED)][f] for f in fields) == (3, 2, 1, 1, 0.5, False)
    assert tuple(rows[month(NO_RESULTS)][f] for f in fields) == (2, 0, 0, 2, None, False)
    assert tuple(rows[month(RECENT)][f] for f in fields) == (2, 0, 0, 2, None, True)


def test_donor_trends_keep_working_for_a_month_without_results(client, auth_headers, programme):
    response = client.get("/analytics/donors/trends", headers=auth_headers)
    assert response.status_code == 200, response.text
    rows = {r["month"]: r for r in response.json()["trends"][DONOR]}
    assert (rows[month(NO_RESULTS)]["pregnancy_rate"], rows[month(RECENT)]["incomplete"]) == (None, True)


def test_dashboard_trend_marks_awaiting_and_incomplete_periods(client, auth_headers, programme):
    response = client.get("/dashboard/trends", headers=auth_headers, params={
        "metric": "pregnancy_rate", "granularity": "month", "date_from": "2025-01-01", "date_to": TODAY.isoformat()})
    assert response.status_code == 200, response.text
    points = {p["bucket_label"]: p for p in response.json()["points"]}
    fields = ("value", "n", "awaiting", "incomplete")
    assert tuple(points[month(SETTLED)][f] for f in fields) == (50.0, 2, 1, False)
    assert tuple(points[month(NO_RESULTS)][f] for f in fields) == (None, 0, 2, False)
    assert tuple(points[month(RECENT)][f] for f in fields) == (None, 0, 2, True)


def test_gallery_months_mark_the_incomplete_ones(client, auth_headers, programme):
    response = client.get("/dashboard/charts", headers=auth_headers)
    assert response.status_code == 200, response.text
    rows = {r["month"]: r for r in response.json()["trends"]}
    assert (rows[month(SETTLED)]["incomplete"], rows[month(RECENT)]["incomplete"]) == (False, True)
    assert (rows[month(RECENT)]["n_transfers"], rows[month(RECENT)]["n_with_outcome"]) == (2, 0)


def test_a_lab_batch_not_counted_yet_is_awaiting_not_zero(client, auth_headers, db_session, admin_org_id, programme):
    """17 imported batches have oocytes used and no mature count; each lowered the maturation rate as if none matured."""
    opu = OPUSession(organization_id=admin_org_id, donor_id=programme.donor_id, opu_date=SETTLED)
    db_session.add(opu)
    db_session.flush()
    recent = TODAY - timedelta(days=2)
    for ivf_date, used, mature in [(SETTLED, 10, 8), (SETTLED, 10, None), (recent, 10, None)]:
        db_session.add(IVFBatch(organization_id=admin_org_id, opu_id=opu.opu_id, ivf_date=ivf_date,
                                oocytes_used=used, mature_oocytes=mature))
    db_session.flush()
    response = client.get("/dashboard/trends", headers=auth_headers, params={
        "metric": "maturation_rate", "granularity": "month", "date_from": "2025-01-01", "date_to": TODAY.isoformat()})
    assert response.status_code == 200, response.text
    points = {p["bucket_label"]: p for p in response.json()["points"]}
    fields = ("value", "n", "awaiting", "incomplete")
    assert tuple(points[month(SETTLED)][f] for f in fields) == (80.0, 10, 1, False)
    assert tuple(points[month(recent)][f] for f in fields) == (None, 0, 1, True)


def test_the_api_and_the_offline_tool_use_the_same_window():
    from ml.analytics.config import PC1_RESULTS_ARRIVE_WITHIN_DAYS as offline

    assert PC1_RESULTS_ARRIVE_WITHIN_DAYS == offline == 60  # SRS Appendix F: first check 25 to 60 days after transfer
    assert LAB_RESULTS_ARRIVE_WITHIN_DAYS == 7
