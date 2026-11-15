"""Regression: artificial insemination records (migration 024, PLAN step 3.2, DEC-96; SRS FR4.30 to FR4.36).

The workbook's insemination cycles had no table. A cycle counts as an insemination only when one is recorded, with
its date (FR4.36); the database refuses a cycle that says otherwise.
"""
from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import InseminationCheck, InseminationCycle, InseminationTreatment

from .two_organizations import add_organization


def _cycle(org_id, **fields):
    return InseminationCycle(organization_id=org_id, animal_tag="COW-1", **fields)


@pytest.mark.parametrize("fields", [
    {"decision": "Inseminated"},                                          # an insemination needs its date
    {"decision": "Not recorded", "insemination_date": date(2026, 3, 18)},  # a date means one was recorded
    {"decision": "Maybe"},
    {"decision": "Not recorded", "follicle_side": "Middle"},
    {"decision": "Inseminated", "insemination_date": date(2026, 3, 18), "semen_type": "Female"},
])
def test_the_database_refuses_a_cycle_that_contradicts_itself(db_session, admin_org_id, fields):
    db_session.add(_cycle(admin_org_id, **fields))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_a_cycle_keeps_its_steps_and_result(db_session, admin_org_id):
    cycle = _cycle(admin_org_id, decision="Inseminated", insemination_date=date(2026, 3, 18), insemination_time="15:00")
    cycle.treatments = [InseminationTreatment(organization_id=admin_org_id, step=1, treatment_date=date(2026, 3, 8),
                                              treatment_recorded="GnRH")]
    cycle.checks = [InseminationCheck(organization_id=admin_org_id, check_date=None, result="Open",
                                      result_recorded="Non Pregnant")]
    db_session.add(cycle)
    db_session.flush()
    assert [t.treatment_recorded for t in cycle.treatments] == ["GnRH"]
    assert cycle.checks[0].check_date is None and cycle.checks[0].result == "Open"
    db_session.delete(cycle)
    db_session.flush()
    assert db_session.query(InseminationTreatment).filter_by(cycle_id=cycle.cycle_id).count() == 0


def test_a_cycle_cannot_point_at_another_organizations_client(db_session, admin_org_id):
    from app.models import Client
    from app.services.tenancy import CrossOrganizationReference

    other = add_organization(db_session, "insemination-elsewhere")
    foreign = Client(organization_id=other.organization_id, name="Elsewhere")
    db_session.add(foreign)
    db_session.flush()
    db_session.add(_cycle(admin_org_id, client_id=foreign.client_id))
    with pytest.raises(CrossOrganizationReference):
        db_session.flush()
    db_session.rollback()
