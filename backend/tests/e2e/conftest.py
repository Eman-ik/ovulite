"""Shared fixtures for the live end-to-end checks (see README.md in this folder).

Every check calls a running backend over HTTP, as a user would. They are skipped unless OVULITE_E2E_URL is set, and
they stop before writing anything unless the backend's database is the QA copy (it holds the marker account that
make_qa_db.py creates).
"""
import httpx
import pytest

from tests.e2e.helpers import ADMIN_PASSWORD, BASE, MARKER, PASSWORD, STAFF, VIEWER, bearer, login


@pytest.fixture(scope="session")
def client():
    if not BASE:
        pytest.skip("OVULITE_E2E_URL is not set; the live checks need a running backend (tests/e2e/README.md)")
    with httpx.Client(base_url=BASE, timeout=120) as http:
        yield http


@pytest.fixture(scope="session")
def admin(client) -> dict:
    response = login(client, "admin", ADMIN_PASSWORD)
    assert response.status_code == 200, f"admin sign-in failed: {response.text}"
    headers = bearer(response)
    users = client.get("/admin/users", headers=headers, params={"search": MARKER, "page_size": 100}).json()
    if not any(u["username"] == MARKER for u in users.get("items", [])):
        pytest.exit(f"The backend at {BASE} does not use the QA database (no {MARKER} account). "
                    "Run tests/e2e/make_qa_db.py and point the backend at ovulite_qa. Nothing was written.", returncode=2)
    return headers


@pytest.fixture(scope="session")
def headers(client, admin) -> dict:
    """Signed-in headers for every role, creating the QA accounts the way an administrator and a prospect would."""
    tokens = {"admin": admin}

    def exists(username):
        # Asked of the user list: trying to sign in would spend this machine's failed sign-ins (FR1.22, PLAN 2.5).
        found = client.get("/admin/users", headers=admin, params={"search": username, "page_size": 100}).json()
        return any(user["username"] == username for user in found["items"])

    for role, username in STAFF.items():
        if not exists(username):
            created = client.post("/admin/users", headers=admin, json={
                "username": username, "password": PASSWORD, "role": role,
                "email": f"{username}@ovulite-qa.org", "full_name": username})
            assert created.status_code == 201, created.text
        response = login(client, username)
        assert response.status_code == 200, response.text
        tokens[role] = bearer(response)
    if not exists(VIEWER):
        signed_up = client.post("/auth/register", json={
            "username": VIEWER, "password": PASSWORD, "email": "qa_viewer@ovulite-qa.org", "full_name": "QA Viewer",
            "signup_reason": "QA: a prospective client's account for the live checks"})
        assert signed_up.status_code == 201, signed_up.text
        approved = client.post(f"/admin/users/{signed_up.json()['user_id']}/approve", headers=admin)
        assert approved.status_code == 200, approved.text
    tokens["viewer"] = bearer(login(client, VIEWER))
    return tokens


@pytest.fixture(scope="session")
def read_endpoints(client) -> list:
    """Every GET route that takes no path parameter, from the backend's own OpenAPI description."""
    spec = client.get("/openapi.json").json()
    return sorted(path for path, ops in spec["paths"].items() if "get" in ops and "{" not in path)


@pytest.fixture(scope="session")
def transfers(client, admin) -> list:
    page = client.get("/transfers/", headers=admin, params={"page_size": 100})
    assert page.status_code == 200, page.text
    return page.json()["items"]
