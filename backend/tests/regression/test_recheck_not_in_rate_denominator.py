"""Regression: "Recheck" counted as not pregnant in the dashboard's pregnancy rate.

Five dashboard rates (the KPI, its sparkline, the trend, the 30-day alert and the performance table) divided by
every transfer with any PC1 result, Recheck included. A recheck is a result not known yet, so each one lowered the
rate as if the cow were open. With 3 pregnant, 3 open and 2 rechecks the rate is 50%, not 37.5%.
"""
from datetime import date

from app.models import ETTransfer, Technician

RANGE = {"date_from": "2026-01-01", "date_to": "2026-01-31"}


def seed(db_session, organization_id):
    tech = Technician(organization_id=organization_id, name="Recheck regression")
    db_session.add(tech)
    db_session.flush()
    results = ["Pregnant"] * 3 + ["Open"] * 3 + ["Recheck"] * 2
    for i, result in enumerate(results):
        db_session.add(ETTransfer(organization_id=organization_id, et_number=7000 + i, et_date=date(2026, 1, 5 + i),
                                  pc1_result=result, technician_id=tech.technician_id))
    db_session.flush()
    return tech


def test_kpi_rate_excludes_rechecks(client, auth_headers, admin_org_id, db_session):
    seed(db_session, admin_org_id)
    response = client.get("/dashboard/kpis", params=RANGE, headers=auth_headers)
    assert response.status_code == 200, response.text
    rate = next(k for k in response.json()["kpis"] if k["key"] == "pregnancy_rate")
    assert rate["value"] == 50.0


def test_trend_rate_excludes_rechecks(client, auth_headers, admin_org_id, db_session):
    seed(db_session, admin_org_id)
    response = client.get("/dashboard/trends", params={**RANGE, "metric": "pregnancy_rate", "granularity": "month"},
                          headers=auth_headers)
    assert response.status_code == 200, response.text
    points = [p for p in response.json()["points"] if p["n"]]
    assert [(p["value"], p["n"]) for p in points] == [(50.0, 6)]


def test_technician_cases_exclude_rechecks(client, auth_headers, admin_org_id, db_session):
    """FR7.27 (Phase 7e): technicians are compared by app/services/comparisons.py, which counts as the KPI does."""
    from app.services import comparisons
    tech = seed(db_session, admin_org_id)
    mine = [c for c in comparisons.cases(db_session, admin_org_id) if c.technician == tech.name]
    assert (len(mine), sum(c.pregnant for c in mine)) == (6, 3)  # 8 transfers, 2 rechecks, 50%
