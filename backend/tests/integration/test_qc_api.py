"""Integration tests for QC API endpoints.

QC is computed from the signed-in user's organization's records in the database. It used to read JSON artifacts
built from one CSV export, identical for every organization; these tests pin the replacement.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.models import ETTransfer, Organization


def _transfers(db_session, organization_id, n, start=7000, **values):
    for i in range(n):
        db_session.add(ETTransfer(organization_id=organization_id, et_number=start + i,
                                  et_date=date(2026, 1 + i % 2, 1 + i % 28), **values))
    db_session.flush()


@pytest.mark.integration
def test_qc_run_computes_from_the_organizations_own_records(client, auth_headers, admin_org_id, db_session):
    other = Organization(name="QC other org", slug="qc-other-org")
    db_session.add(other)
    db_session.flush()
    _transfers(db_session, admin_org_id, 3)
    _transfers(db_session, other.organization_id, 5, start=9000)

    response = client.post("/qc/run", headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body.get("status") == "complete"
    assert "alert_count" in body
    # Only this organization's three transfers; the other organization's five are not visible.
    assert body["summary"]["total_records"] == 3
    assert body["summary"]["data_source"].startswith("3 transfer records of your organization")
    assert client.get("/qc/summary", headers=auth_headers).json()["total_records"] == 3


@pytest.mark.integration
def test_qc_reports_unavailable_values_as_null_not_zero(client, auth_headers, admin_org_id, db_session):
    empty = client.get("/qc/summary", headers=auth_headers).json()
    assert empty["total_records"] == 0 and empty["total_batches"] == 0
    assert empty["anomaly_rate"] is None  # nothing assessed: no rate, not 0%

    # Adding records changes what QC reads, so the cached result is replaced.
    _transfers(db_session, admin_org_id, 4)  # no pregnancy check results
    body = client.get("/qc/summary", headers=auth_headers).json()
    assert body["total_records"] == 4
    assert body["transfers_with_result"] == 0
    assert body["global_pregnancy_rate"] is None


@pytest.mark.integration
def test_qc_synthetic_self_test_never_changes_the_shown_figures(client, auth_headers, admin_org_id, db_session):
    _transfers(db_session, admin_org_id, 6, pc1_result="Open")
    before = client.get("/qc/summary", headers=auth_headers).json()
    run = client.post("/qc/run", params={"with_synthetic": True}, headers=auth_headers)
    assert run.status_code == 200, run.text
    assert run.json()["synthetic"] is True
    after = client.get("/qc/summary", headers=auth_headers).json()
    assert after == before
    assert after["total_records"] == 6


@pytest.mark.integration
def test_qc_summary_contract(client, auth_headers):
    response = client.get("/qc/summary", headers=auth_headers)
    assert response.status_code == 200, response.text

    body = response.json()
    required = [
        "total_records",
        "total_batches",
        "anomalous_batches",
        "anomaly_rate",
        "chart_alerts",
        "total_alerts",
        "technicians_analyzed",
        "protocols_analyzed",
        "months_analyzed",
    ]
    for key in required:
        assert key in body


@pytest.mark.integration
def test_qc_anomalies_contract_and_filtering(client, auth_headers):
    response = client.get("/qc/anomalies", headers=auth_headers)
    assert response.status_code == 200, response.text

    body = response.json()
    assert "alerts" in body and isinstance(body["alerts"], list)
    assert "total" in body
    assert "critical_count" in body
    assert "warning_count" in body
    assert "info_count" not in body  # there is no "Info" severity (SRS BR8.3)

    if body["alerts"]:
        a = body["alerts"][0]
        # Frontend-required shape
        for key in [
            "alert_type",
            "entity_type",
            "entity_id",
            "severity",
            "metric",
            "description",
            "expected_low",
            "expected_high",
            "methods",
        ]:
            assert key in a

    # Severity filter behavior
    filtered = client.get("/qc/anomalies?severity=critical&limit=5", headers=auth_headers)
    assert filtered.status_code == 200, filtered.text
    f_body = filtered.json()
    assert len(f_body["alerts"]) <= 5
    for a in f_body["alerts"]:
        assert a["severity"] == "critical"


@pytest.mark.integration
def test_qc_charts_contract_matches_frontend_expectations(client, auth_headers):
    response = client.get("/qc/charts", headers=auth_headers)
    assert response.status_code == 200, response.text

    body = response.json()
    assert "charts" in body and isinstance(body["charts"], list)
    assert "metrics" in body and isinstance(body["metrics"], list)

    if body["charts"]:
        chart = body["charts"][0]
        for key in ["metric", "periods", "ewma", "cusum", "alerts"]:
            assert key in chart

        if chart["ewma"]:
            p = chart["ewma"][0]
            for key in ["value", "ewma", "target", "ucl", "lcl", "out_of_control"]:
                assert key in p

        if chart["cusum"]:
            p = chart["cusum"][0]
            for key in [
                "value",
                "cusum_pos",
                "cusum_neg",
                "threshold_pos",
                "threshold_neg",
                "shift_detected",
                "shift_direction",
            ]:
                assert key in p


@pytest.mark.integration
def test_qc_runs_contract_and_the_unadjusted_technician_rates_are_gone(client, auth_headers):
    assert client.post("/qc/run", headers=auth_headers).status_code == 200
    runs = client.get("/qc/runs", headers=auth_headers)
    assert runs.status_code == 200, runs.text
    for key in ("run_key", "status", "run_at", "run_by", "records", "observations", "settings", "software_version"):
        assert key in runs.json()[0]
    # SRS FR7.27: technicians are compared, adjusted for their cases, on /research/technicians only.
    assert client.get("/qc/technicians", headers=auth_headers).status_code in (404, 405)


@pytest.mark.integration
@pytest.mark.parametrize(
    "endpoint,method",
    [
        ("/qc/summary", "get"),
        ("/qc/anomalies", "get"),
        ("/qc/charts", "get"),
        ("/qc/runs", "get"),
        ("/qc/run", "post"),
    ],
)
def test_qc_endpoints_require_auth(client, endpoint, method):
    response = getattr(client, method)(endpoint)
    assert response.status_code == 401, f"Expected 401 for {method.upper()} {endpoint}"
