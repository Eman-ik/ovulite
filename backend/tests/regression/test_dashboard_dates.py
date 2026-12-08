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


def test_dec170_with_no_dates_the_dashboard_counts_the_whole_programme(client, auth_headers, db_session, admin_org_id):
    """DEC-170 (owner, 8 December): with no dates chosen the window runs from the first record to the latest real
    transfer, not the last 90 days. The pregnancy estimate page shows this window's PC1 rate as the programme's: on the
    demo the 90 days gave 60.5% from 301 results, the whole programme 44.8% from 2,346."""
    from datetime import date, timedelta

    from app.models.et_transfer import ETTransfer
    from tests.et_numbers import next_et_number

    today = date.today()
    old = today - timedelta(days=700)
    for on, result in ((old, "Pregnant"), (today - timedelta(days=3), "Open"), (date(2031, 1, 1), None)):
        db_session.add(ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=on, pc1_result=result))
    db_session.commit()
    window = client.get("/dashboard/kpis", headers=auth_headers).json()
    start, end = date.fromisoformat(window["date_from"]), date.fromisoformat(window["date_to"])
    assert start <= old and today - timedelta(days=3) <= end <= today  # a record dated 2031 moves neither end (FR7.28)
    assert start >= date(2000, 1, 1)
    explicit = client.get("/dashboard/kpis", headers=auth_headers,
                          params={"date_from": "2000-01-01", "date_to": window["date_to"]}).json()
    figures = lambda body: {k["key"]: (k["value"], k.get("detail")) for k in body["kpis"]}  # noqa: E731
    assert figures(window) == figures(explicit)  # the same records as asking for everything
    # Nothing was recorded before the first record: no change is computed, and each card says so.
    assert all(k["delta_pct"] is None and k["delta_direction"] is None for k in window["kpis"])
    assert {k["comparison_label"] for k in window["kpis"]} == {"all records; nothing earlier to compare with"}
    trend = client.get("/dashboard/trends", headers=auth_headers, params={"metric": "pregnancy_rate"}).json()
    assert trend["granularity"] == "month" and trend["points"][0]["bucket_label"] <= old.strftime("%Y-%m")
    assert len(trend["points"]) >= 23  # every month from the first record, not three


def test_dec170_performance_bars_are_judged_against_the_programme_rate(client, auth_headers, db_session, admin_org_id):
    """DEC-170 (owner, 9 December): the Performance panel's yardstick is the programme's PC1 rate under the same filters,
    sent with the answer, and each bar's own sample is its transfers with a result. The screen used the average of the
    bars it drew, weighted by every transfer (awaiting ones too), and never said what it was; on the demo that called a
    sire at 53% (95% 44.6% to 61.3%) clearly above a programme at 44.8%."""
    from datetime import date, timedelta

    from app.models.et_transfer import ETTransfer
    from app.models.protocol import Protocol
    from tests.et_numbers import next_et_number

    on = date.today() - timedelta(days=100)
    made = {}
    for name, pregnant, open_, awaiting in (("DEC170 yardstick A", 24, 6, 10), ("DEC170 yardstick B", 6, 24, 0)):
        protocol = Protocol(organization_id=admin_org_id, name=name)
        db_session.add(protocol)
        db_session.flush()
        made[name] = protocol.protocol_id
        for result in ["Pregnant"] * pregnant + ["Open"] * open_ + [None] * awaiting:
            db_session.add(ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=on,
                                      protocol_id=protocol.protocol_id, pc1_result=result))
    db_session.commit()

    body = client.get("/dashboard/performance", headers=auth_headers, params={"dimension": "protocol", "limit": 50}).json()
    rows = {r["id"]: r for r in body["rows"]}
    a, b = rows[made["DEC170 yardstick A"]], rows[made["DEC170 yardstick B"]]
    assert (a["n_transfers"], a["n_with_result"], a["pregnant"], a["pregnancy_rate"]) == (40, 30, 24, 80.0)
    assert (b["n_transfers"], b["n_with_result"], b["pregnant"], b["pregnancy_rate"]) == (30, 30, 6, 20.0)
    # The yardstick is the programme's, over every transfer with a result, the same rate the KPI card shows.
    kpi = next(k for k in client.get("/dashboard/kpis", headers=auth_headers).json()["kpis"] if k["key"] == "pregnancy_rate")
    assert body["programme_rate"] == kpi["value"]
    assert body["programme_with_result"] >= 60 and body["programme_pregnant"] >= 30
    assert body["programme_rate"] == round(body["programme_pregnant"] / body["programme_with_result"] * 100, 1)
    # Under a filter the yardstick follows it: one protocol is its own programme.
    only_b = client.get("/dashboard/performance", headers=auth_headers,
                        params={"dimension": "protocol", "protocol_id": made["DEC170 yardstick B"]}).json()
    assert (only_b["programme_rate"], only_b["programme_with_result"], only_b["programme_pregnant"]) == (20.0, 30, 6)
