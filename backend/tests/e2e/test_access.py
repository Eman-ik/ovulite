"""Accounts and access, checked live (SRS Module 1, §2.3.1, SEC-1, SEC-17)."""
import pytest

from tests.e2e.helpers import PASSWORD, login, unique

pytestmark = pytest.mark.e2e

# Read endpoints that answer without signing in, on purpose; the public results carry totals only (FR7.30).
PUBLIC_READS = {"/", "/health", "/public/options", "/public/breeds", "/public/results"}

# Staff data an outsider must never read (SEC-17). Today every one of them answers a viewer.
STAFF_READS = ["/transfers/", "/cases/", "/donors/", "/recipients/", "/sires/", "/embryos/", "/opu-sessions/",
               "/ivf-batches/", "/lab/board", "/lab/inventory", "/vet/board", "/qc/summary", "/research/donor-sire",
               "/research/protocols", "/predict/history"]


def test_sec1_reads_need_a_login(client, read_endpoints):
    open_without_login = [p for p in read_endpoints if p not in PUBLIC_READS and client.get(p).status_code != 401]
    assert open_without_login == []


def test_fr1_13_no_second_organization(client):
    response = client.post("/auth/register-organization",
                           json={"name": "Second", "slug": unique("second"), "username": unique("x"), "password": PASSWORD})
    assert response.status_code == 410


def test_fr1_12_sign_up_cannot_choose_a_role(client):
    response = client.post("/auth/register", json={"username": unique("qa_role"), "password": PASSWORD,
                                                   "email": f"{unique('r')}@ovulite-qa.org", "role": "admin"})
    assert response.status_code == 403


def test_fr1_15_pending_account_is_told_it_waits(client):
    username = unique("qa_pending")
    signed_up = client.post("/auth/register", json={"username": username, "password": PASSWORD,
                                                    "email": f"{username}@ovulite-qa.org",
                                                    "signup_reason": "QA: a pending prospect"})
    assert signed_up.status_code == 201
    response = login(client, username)
    assert response.status_code == 403
    assert "approval" in response.json()["detail"].lower()


def test_fr1_23_demonstration_sign_in_is_off(client):
    response = client.post("/auth/google/mock")
    assert response.status_code == 403
    assert "disabled" in response.json()["detail"]


@pytest.mark.parametrize("method,path", [("post", "/api/autonomous-agent/query"), ("get", "/api/autonomous-agent/watchdog/status"),
                                         ("post", "/grade/similar-cases")])
def test_fr11_1_and_fr6_13_retired_features_are_gone(client, admin, method, path):
    assert getattr(client, method)(path, headers=admin).status_code == 404


def test_fr1_9_short_password_refused(client):
    response = client.post("/auth/register", json={"username": unique("qa_short"), "password": "abcd1234",
                                                   "email": f"{unique('s')}@ovulite-qa.org"})
    assert response.status_code == 422


def test_fr1_18_approval_grants_viewer_only(client, admin):
    username = unique("qa_prospect")
    signed_up = client.post("/auth/register", json={"username": username, "password": PASSWORD,
                                                    "email": f"{username}@ovulite-qa.org",
                                                    "signup_reason": "QA: a prospect to approve"})
    approved = client.post(f"/admin/users/{signed_up.json()['user_id']}/approve", headers=admin,
                           json={"role": "veterinarian"})
    assert approved.status_code == 422
    approved = client.post(f"/admin/users/{signed_up.json()['user_id']}/approve", headers=admin)
    assert (approved.status_code, approved.json()["role"]) == (200, "viewer")


def test_fr1_6_lockout_after_five_failures(client, admin):
    username = unique("qa_lockout")
    created = client.post("/admin/users", headers=admin, json={"username": username, "password": PASSWORD,
                                                               "role": "veterinarian", "email": f"{username}@ovulite-qa.org"})
    assert created.status_code == 201
    # The wrong passwords come from another address (the QA app believes X-Forwarded-For from this machine), so this
    # machine's own allowance of failed sign-ins (FR1.22, 10 a minute) is left for the other checks.
    elsewhere = {"X-Forwarded-For": "203.0.113.66"}
    for _ in range(5):
        client.post("/auth/login", data={"username": username, "password": "wrong-password"}, headers=elsewhere)
    assert client.post("/auth/login", data={"username": username, "password": PASSWORD}, headers=elsewhere).status_code != 200


def test_od_analytics_for_administrators_and_researchers_only(client, headers):
    assert client.get("/analytics/kpis", headers=headers["veterinarian"]).status_code == 403
    assert client.get("/analytics/kpis", headers=headers["embryologist"]).status_code == 403
    assert client.get("/analytics/kpis", headers=headers["researcher"]).status_code == 200


RECORD_READS = ["/transfers/", "/recipients/", "/donors/", "/embryos/", "/clients/", "/orders/", "/opu-sessions/", "/ivf-batches/", "/lab/board",
                "/qc/summary", "/vet/worklist", "/inseminations/", "/predict/history", "/technicians/", "/laboratories/"]


@pytest.mark.parametrize("path", RECORD_READS)
def test_dec146_the_researcher_reads_no_record(client, headers, path):
    assert client.get(path, headers=headers["researcher"]).status_code == 403
    assert client.get(path, headers=headers["admin"]).status_code == 200


def test_dec193_the_researcher_reads_names_on_screen_and_codes_in_files(client, headers):
    names = {t["name"] for t in client.get("/technicians/", headers=headers["admin"], params={"page_size": 100}).json()["items"]}
    sites = {t["name"] for t in client.get("/laboratories/", headers=headers["admin"], params={"page_size": 100}).json()["items"]}
    for path in ("/research/technicians", "/research/technician-protocol", "/research/trends", "/research/completeness", "/research/attribution",
                 "/dashboard/filters", "/analytics/groups", "/analytics/laboratory", "/analytics/explore"):
        answer = client.get(path, headers=headers["researcher"])
        assert answer.status_code == 200, (path, answer.text[:200])
    rows = client.get("/research/technicians", headers=headers["researcher"]).json()["rows"]
    assert rows and {r["technician"] for r in rows} <= names, rows[:2]
    # The file they download stays coded, and filtering by a person stays the administrators' (FR7.27).
    coded = client.get("/reports/export/coded-transfers", headers=headers["researcher"])
    assert coded.status_code == 200, coded.text[:200]
    found = [n for n in names | sites if n and len(n) > 3 and n in coded.text]
    assert not found, found[:3]
    assert client.get("/analytics/explore", headers=headers["researcher"], params={"technician_id": 1}).status_code == 403


def test_fr10_2_viewers_cannot_export(client, headers):
    assert client.get("/reports/export/transfers", headers=headers["viewer"]).status_code == 403
    assert client.get("/reports/export/transfers", headers=headers["veterinarian"]).status_code == 200


@pytest.mark.parametrize("path", STAFF_READS)
def test_sec17_viewer_cannot_read_staff_data(client, headers, path):
    assert client.get(path, headers=headers["viewer"]).status_code in (401, 403)


def test_fr9_1_viewer_cannot_use_the_literature_assistant(client, headers):
    response = client.post("/literature/query", headers=headers["viewer"], json={"question": "CL size and pregnancy"})
    assert response.status_code in (401, 403)


LAB_READS = ["/ivf-batches/", "/lab/board", "/lab/inventory", "/qc/summary"]


@pytest.mark.parametrize("path", LAB_READS)
def test_dec82_veterinarians_do_no_lab_work(client, headers, path):
    assert client.get(path, headers=headers["veterinarian"]).status_code == 403
    assert client.get(path, headers=headers["embryologist"]).status_code == 200


def test_dec178_the_vet_records_the_opu_and_the_lab_reads_it(client, headers):
    for role in ("veterinarian", "embryologist"):
        assert client.get("/opu-sessions/", headers=headers[role]).status_code == 200, role
    assert client.post("/opu-sessions/", headers=headers["embryologist"], json={"opu_date": "2026-01-15"}).status_code == 403


def test_dec82_grading_runs_in_the_lab_only(client, headers):
    assert client.post("/grade/embryo", headers=headers["veterinarian"]).status_code == 403
    assert client.get("/embryos/", headers=headers["veterinarian"]).status_code == 200, "the vet still chooses embryos"


def test_fr7_11_each_role_gets_its_own_dashboard(client, headers):
    keys = lambda role: {k["key"] for k in client.get("/dashboard/kpis", headers=headers[role]).json()["kpis"]}
    assert keys("veterinarian") <= {"transferable_embryos", "transfers_completed", "pregnancy_rate"}
    assert keys("embryologist") <= {"oocytes_recovered", "maturation_rate", "cleavage_rate", "blastocyst_rate"}
    assert all("model_auc" not in keys(role) for role in ("admin", "veterinarian", "embryologist", "researcher"))
    assert client.get("/dashboard/operations", headers=headers["researcher"]).status_code == 403
    assert client.get("/dashboard/charts", headers=headers["veterinarian"]).status_code == 403
    assert client.get("/dashboard/charts", headers=headers["researcher"]).status_code == 200


def test_fr1_12_fr1_25_a_prospect_gives_a_reason_and_can_ask_for_a_consultation(client, headers, admin):
    """Migration 030 (DEC-102), on PostgreSQL: a sign-up without a reason is refused; an approved viewer's consultation
    request reaches the administrators, and its status reaches the viewer."""
    username = unique("qa_reasonless")
    refused = client.post("/auth/register", json={"username": username, "password": PASSWORD,
                                                  "email": f"{username}@ovulite-qa.org"})
    assert refused.status_code == 422
    message = f"QA: a consultation about {unique('herd')}"
    sent = client.post("/consultations/", headers=headers["viewer"], json={"message": message})
    assert sent.status_code == 201 and sent.json()["status"] == "Open", sent.text
    listed = next(c for c in client.get("/consultations/", headers=admin).json() if c["message"] == message)
    assert listed["requester"] and listed["status"] == "Open"
    assert client.patch(f"/consultations/{listed['request_id']}", headers=admin,
                        json={"status": "Handled"}).status_code == 200
    mine = {c["request_id"]: c["status"] for c in client.get("/consultations/mine", headers=headers["viewer"]).json()}
    assert mine[listed["request_id"]] == "Handled"


def test_fr7_30_fr7_32_outsiders_see_totals_only(client, headers, admin):
    """Demo critical path item 3 (DEC-107), on PostgreSQL: the public results need no sign-in and carry no animal,
    farm or other identity from the records; the viewer page is for viewers (and administrators), not staff."""
    public = client.get("/public/results")
    assert public.status_code == 200, public.text
    body = public.json()
    assert body["transfers_total"] > 0 and body["first_check"]["with_result"] > 0 and body["as_of"]
    transfers = client.get("/transfers/", headers=admin, params={"page_size": 50}).json()["items"]
    identities = {t.get("recipient_tag") for t in transfers} | {t.get("farm_location") for t in transfers}
    text = public.text.lower()
    # Tags that are plain numbers ("2025") could match a month or a count by chance; compare the ones with letters.
    leaked = sorted(i for i in identities if i and len(str(i)) > 3 and any(c.isalpha() for c in str(i))
                    and str(i).lower() in text)
    assert not leaked, leaked
    for group in body["monthly"] + body["fresh_or_frozen"]:
        if group["first_check"]["with_result"] < body["min_group"]:
            assert group["first_check"]["hidden"] and group["first_check"]["rate_pct"] is None
    viewer = client.get("/viewer/results", headers=headers["viewer"])
    assert viewer.status_code == 200 and "retained" in viewer.json(), viewer.text
    assert client.get("/viewer/results", headers=headers["veterinarian"]).status_code == 403
