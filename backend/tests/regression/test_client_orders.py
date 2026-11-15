"""Regression: client orders and their lines (migration 025, PLAN step 3.2, DEC-97; SRS FR2.53 to FR2.59).

Orders follow SRS §3.12.9 (New, In progress, Completed, Cancelled with a reason). A transfer serves at most one order
line (FR2.55), which a single link on the transfer guarantees.
"""
import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Client, ClientOrder, ClientOrderLine

from .two_organizations import add_organization


@pytest.fixture
def client_row(db_session, admin_org_id):
    row = Client(organization_id=admin_org_id, name="Order client")
    db_session.add(row)
    db_session.flush()
    return row


@pytest.mark.parametrize("fields", [
    {"status": "Shipped"},
    {"status": "Cancelled"},                 # a cancelled order needs its reason
    {"pregnancies_ordered": -1},
    {"donor_supplied_by": "Neighbour"},
])
def test_the_database_refuses_an_order_that_breaks_its_rules(db_session, admin_org_id, client_row, fields):
    db_session.add(ClientOrder(organization_id=admin_org_id, client_id=client_row.client_id, **fields))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


@pytest.mark.parametrize("fields", [{"purpose": "Cloning"}, {"semen_type": "Female"}, {"quantity": -2}])
def test_the_database_refuses_a_line_that_breaks_its_rules(db_session, admin_org_id, client_row, fields):
    order = ClientOrder(organization_id=admin_org_id, client_id=client_row.client_id)
    order.lines = [ClientOrderLine(organization_id=admin_org_id, **fields)]
    db_session.add(order)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_an_order_keeps_its_reported_figures_apart_and_its_lines_go_with_it(db_session, admin_org_id, client_row):
    order = ClientOrder(organization_id=admin_org_id, client_id=client_row.client_id, status="Cancelled",
                        cancel_reason="Client withdrew", pregnancies_ordered=5, reported_first_check=3,
                        reported_remaining=2)
    order.lines = [ClientOrderLine(organization_id=admin_org_id, quantity=1, sire_recorded="Whiskey 60/1")]
    db_session.add(order)
    db_session.flush()
    line_id = order.lines[0].line_id
    db_session.delete(order)
    db_session.flush()
    assert db_session.get(ClientOrderLine, line_id) is None


def test_an_order_cannot_name_another_organizations_client(db_session, admin_org_id):
    from app.services.tenancy import CrossOrganizationReference

    other = add_organization(db_session, "orders-elsewhere")
    foreign = Client(organization_id=other.organization_id, name="Elsewhere")
    db_session.add(foreign)
    db_session.flush()
    db_session.add(ClientOrder(organization_id=admin_org_id, client_id=foreign.client_id))
    with pytest.raises(CrossOrganizationReference):
        db_session.flush()
    db_session.rollback()
