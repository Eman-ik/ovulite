"""Regression: the API served analytics and CSV exports to roles whose screens hide them.

Owner decisions (2026-11-01): exports and analytics are not available to viewers, analytics are blocked for
embryologists and vets for now (matching the screens), and admin and organization_admin are the same role, so the
file import accepts both.
"""
import pytest

from .two_organizations import add_user, headers, login

ROLES = ["admin", "organization_admin", "embryologist", "veterinarian", "et team", "researcher", "viewer"]
ANALYTICS = {"admin", "organization_admin", "researcher"}
EXPORT = {"admin", "organization_admin", "embryologist", "veterinarian", "et team", "researcher"}


@pytest.fixture
def role_headers(client, db_session, admin_org_id, analytics_records):
    tokens = {}
    for role in ROLES:
        username = f"access_{role.replace(' ', '_')}"
        add_user(db_session, admin_org_id, username, role)
        tokens[role] = headers(login(client, username))
    return tokens


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("path", ["/analytics/kpis", "/analytics/donors", "/analytics/biomarkers"])
def test_analytics_are_for_admins_and_researchers(client, role_headers, role, path):
    status = client.get(path, headers=role_headers[role]).status_code
    assert status == (200 if role in ANALYTICS else 403), (role, path, status)


@pytest.mark.parametrize("role", ROLES)
def test_exports_are_for_everyone_but_viewers(client, role_headers, role):
    assert client.get("/reports/datasets", headers=role_headers[role]).status_code == (200 if role in EXPORT else 403)
    # A record with names is not the researcher's (DEC-146); their file has codes instead.
    records = client.get("/reports/export/transfers", headers=role_headers[role]).status_code
    assert records == (200 if role in EXPORT - {"researcher"} else 403), (role, records)
    coded = client.get("/reports/export/coded-transfers", headers=role_headers[role]).status_code
    assert coded == (200 if role in ANALYTICS else 403), (role, coded)


@pytest.mark.parametrize("role", ["admin", "organization_admin"])
def test_both_admin_roles_reach_the_import(client, role_headers, role):
    assert client.get("/import/reports", headers=role_headers[role]).status_code == 200


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("path", ["/research/outcome-factors", "/research/protocols", "/research/donor-sire"])
def test_research_views_are_for_admins_and_researchers(client, role_headers, role, path):
    """Research views were open to viewers. DEC-21 replaced that: outsiders see outcome totals only (PLAN 2.1)."""
    status = client.get(path, headers=role_headers[role]).status_code
    assert status == (200 if role in ANALYTICS else 403), (role, path, status)
