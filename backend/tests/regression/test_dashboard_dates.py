"""Regression: the dashboard and half-typed dates (2 December).

A date field reports every half-typed value: typing 2025 sends "0002-01-02", "0020-01-02", "0202-01-02" on the way. The
KPI request answered 500 on those (its previous period fell before year 1), and the dashboard said it could not load the
data. No record is older than 2000 (FR4.28), so an earlier start counts the same records and answers normally.
"""
import pytest


@pytest.mark.parametrize("date_from", ["0001-01-01", "0002-01-02", "0020-01-02", "0202-01-02", "1999-12-31"])
def test_an_early_start_is_answered_not_refused_or_crashed(client, auth_headers, date_from):
    params = {"date_from": date_from, "date_to": "2026-12-02"}
    for path, extra in (("/dashboard/kpis", {}), ("/dashboard/funnel", {}), ("/dashboard/pipeline", {}), ("/dashboard/charts", {}),
                        ("/dashboard/trends", {"metric": "pregnancy_rate"})):
        response = client.get(path, headers=auth_headers, params={**params, **extra})
        assert response.status_code == 200, (path, response.status_code, response.text[:300])


def test_an_early_start_counts_what_the_year_2000_start_counts(client, auth_headers):
    early = client.get("/dashboard/kpis", headers=auth_headers, params={"date_from": "0002-01-02", "date_to": "2026-12-02"})
    from_2000 = client.get("/dashboard/kpis", headers=auth_headers, params={"date_from": "2000-01-01", "date_to": "2026-12-02"})
    assert early.status_code == from_2000.status_code == 200
    assert early.json()["kpis"] == from_2000.json()["kpis"]


def test_a_half_range_is_still_refused_in_words(client, auth_headers):
    response = client.get("/dashboard/kpis", headers=auth_headers, params={"date_from": "2025-01-02"})
    assert response.status_code == 400 and "together" in response.text
