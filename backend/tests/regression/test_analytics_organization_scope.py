"""Regression: /analytics/* served one CSV export's results to every organization.

The endpoints read JSON files built from docs/dataset/ovulite_cleaned_et_data.csv (482 transfers), so any
organization, including one anyone can register, read the same programme's rates and per-donor rows with donor
tags. Each organization now gets analytics computed from its own records in the database.
"""
from datetime import date, timedelta

import pytest

from app.models import Donor, Embryo, ETTransfer
from app.services import analytics_data

from .two_organizations import add_organization, add_user, headers, login


def seed_transfers(db_session, organization_id, donor_tag, results, breed="Test breed"):
    donor = Donor(organization_id=organization_id, tag_id=donor_tag, breed=breed)
    db_session.add(donor)
    db_session.flush()
    for day, result in enumerate(results):
        embryo = Embryo(organization_id=organization_id, donor_id=donor.donor_id, fresh_or_frozen="Fresh")
        db_session.add(embryo)
        db_session.flush()
        db_session.add(ETTransfer(organization_id=organization_id, embryo_id=embryo.embryo_id, pc1_result=result,
                                  et_date=date(2026, 1, 5) + timedelta(days=day), cl_measure_mm=18))
    db_session.flush()


@pytest.fixture
def two_programmes(client, auth_headers, admin_org_id, db_session):
    analytics_data._cache.clear()
    other = add_organization(db_session, "analytics-other-org")
    add_user(db_session, other.organization_id, "analytics_other_admin", "admin")
    empty = add_organization(db_session, "analytics-empty-org")
    add_user(db_session, empty.organization_id, "analytics_empty_admin", "admin")
    seed_transfers(db_session, admin_org_id, "DONOR-MINE",
                   ["Pregnant", "Pregnant", "Open", "Open", "Open", "Recheck", None])
    seed_transfers(db_session, other.organization_id, "DONOR-THEIRS", ["Open", "Open", "Open", "Open", "Open", "Pregnant"])
    yield {
        "mine": auth_headers,
        "theirs": headers(login(client, "analytics_other_admin")),
        "empty": headers(login(client, "analytics_empty_admin")),
    }
    analytics_data._cache.clear()


def test_each_organization_gets_its_own_kpis(client, two_programmes):
    mine = client.get("/analytics/kpis", headers=two_programmes["mine"])
    theirs = client.get("/analytics/kpis", headers=two_programmes["theirs"])
    assert mine.status_code == 200 and theirs.status_code == 200, (mine.text, theirs.text)
    # Recheck and no-result transfers are counted as transfers but not in the rate's denominator.
    assert {k: mine.json()[k] for k in ("total_transfers", "with_outcome", "pregnant", "open")} == \
        {"total_transfers": 7, "with_outcome": 5, "pregnant": 2, "open": 3}
    assert mine.json()["pregnancy_rate"] == 0.4
    assert {k: theirs.json()[k] for k in ("total_transfers", "with_outcome", "pregnant")} == \
        {"total_transfers": 6, "with_outcome": 6, "pregnant": 1}
    assert mine.json()["fresh_vs_frozen"]["Fresh"] == {"n": 5, "pregnant": 2, "rate": 0.4}


def test_donor_tags_do_not_cross_organizations(client, two_programmes):
    mine = client.get("/analytics/donors", headers=two_programmes["mine"])
    theirs = client.get("/analytics/donors", headers=two_programmes["theirs"])
    assert [d["donor_tag"] for d in mine.json()["donors"]] == ["DONOR-MINE"]
    assert [d["donor_tag"] for d in theirs.json()["donors"]] == ["DONOR-THEIRS"]
    for path in ("/analytics/donors", "/analytics/donors/trends", "/analytics/breeds", "/analytics/trends"):
        assert "DONOR-MINE" not in client.get(path, headers=two_programmes["theirs"]).text, path


def test_an_organization_without_records_gets_no_borrowed_figures(client, two_programmes):
    response = client.get("/analytics/kpis", headers=two_programmes["empty"])
    assert response.status_code == 404
    assert "no transfer records" in response.json()["detail"]


def test_an_unrecorded_value_is_null_not_an_error(client, db_session, two_programmes):
    """The imported data has donors with no breed; pandas calls that NaN, which the response cannot carry."""
    unrecorded = add_organization(db_session, "analytics-unrecorded-org")
    add_user(db_session, unrecorded.organization_id, "analytics_unrecorded_admin", "admin")
    seed_transfers(db_session, unrecorded.organization_id, "DONOR-NO-BREED", ["Open"] * 5 + ["Pregnant"], breed=None)
    response = client.get("/analytics/donors", headers=headers(login(client, "analytics_unrecorded_admin")))
    assert response.status_code == 200, response.text
    assert response.json()["donors"][0]["breed"] is None
    assert "NaN" not in response.text


def test_run_recomputes_the_callers_organization(client, two_programmes):
    response = client.post("/analytics/run", headers=two_programmes["mine"])
    assert response.status_code == 200, response.text
    assert response.json()["total_transfers"] == 7
