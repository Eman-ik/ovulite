"""Regression: the analytics screen showed impossible proportions (SRS FR7.1, FR7.3; found 12 November 2026).

Its funnel put "CL Verified" (transfers with a CL measure, 885) before "Transferred" (931), so on the development data
it showed 105.2% "of previous stage". Its embryo utilization divided every transfer by the embryos named in transfers,
which read 101% on a copy where one transfer had no embryo. The funnel now holds only stages that are part of the one
before, and utilization is embryos transferred over embryos available, from the embryo records (SRS BR7.1).
"""
from datetime import date

import pytest

from app.models import Embryo, ETTransfer
from app.services import analytics_data


@pytest.fixture
def records(db_session, admin_org_id):
    analytics_data._cache.clear()
    org = admin_org_id
    for status in ("Transferred", "Transferred", "Transferred", "Transferable", "In Culture", "Discarded"):
        db_session.add(Embryo(organization_id=org, status=status, fresh_or_frozen="Fresh"))
    db_session.flush()
    used = [e.embryo_id for e in db_session.query(Embryo).filter_by(organization_id=org, status="Transferred")]
    for embryo_id, result, cl in zip(used, ["Pregnant", "Open", None], [18, None, 20]):
        db_session.add(ETTransfer(organization_id=org, embryo_id=embryo_id, et_date=date(2026, 3, 2), pc1_result=result,
                                  cl_measure_mm=cl))
    db_session.add(ETTransfer(organization_id=org, et_date=date(2026, 3, 3), pc1_result="Open", cl_measure_mm=19))
    db_session.flush()
    yield
    analytics_data._cache.clear()


def test_the_funnel_holds_only_stages_inside_each_other(client, auth_headers, records):
    response = client.get("/analytics/funnel", headers=auth_headers)
    assert response.status_code == 200, response.text
    stages = response.json()["stages"]
    assert [(s["stage"], s["count"]) for s in stages] == [("Transferred", 4), ("Outcome Recorded", 3), ("Pregnant", 1)]
    assert all(s["rate_from_previous"] <= 1 for s in stages[1:])
    coverage = {c["label"]: (c["count"], c["total"]) for c in response.json()["coverage"]}
    assert coverage == {"Embryo linked": (3, 4), "CL measure recorded": (3, 4),
                        "Eligibility override recorded": (0, 4)}  # FR4.18, migration 035


def test_embryo_utilization_is_embryos_transferred_over_embryos_available(client, auth_headers, records):
    response = client.get("/analytics/kpis", headers=auth_headers)
    assert response.status_code == 200, response.text
    kpis = response.json()
    # Available: three Transferred and one Transferable; In Culture and Discarded never were.
    assert (kpis["embryos_available"], kpis["embryos_transferred"], kpis["embryo_utilization"]) == (4, 3, 0.75)
