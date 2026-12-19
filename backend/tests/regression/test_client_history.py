"""SRS FR10.15 (Phase 1 step 23, migration 040): a client's full history, with every report produced or sent.

Each client report produced is kept as it was produced: its bytes and their SHA-256, its number among the client's
reports, who produced it, when, and the release that built it. The kept copy is answered as stored, so a report can be
produced again exactly as it was sent, even after the records change. Sending is recorded once, with to whom and by
whom. Before: a report was built and handed over, and nothing of it was kept.
"""
import base64
import hashlib

from app.models.client_report import ClientReport
from app.version import VERSION

from .test_client_report import _setup
from .two_organizations import add_organization, add_user, headers, login


def _ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json() if response.headers.get("content-type", "").startswith("application/json") else response


def test_fr10_15_every_report_produced_is_kept_as_it_was_produced(client, auth_headers, db_session, admin_org_id):
    h, rec = auth_headers, _setup(db_session, admin_org_id)
    a = rec["a"].client_id
    first = _ok(client.get(f"/reports/client/{a}", headers=h, params={"format": "pdf", "delivery": "json"}))
    content = base64.b64decode(first["content_base64"])
    assert first["number"] == 1 and first["sha256"] == hashlib.sha256(content).hexdigest()
    by_file = _ok(client.get(f"/reports/order/{rec['order'].order_id}", headers=h, params={"format": "csv"}))
    assert by_file.headers["X-Report-Id"]  # the file answer names the kept report too

    history = _ok(client.get(f"/reports/client/{a}/history", headers=h))
    assert [o["code"] for o in history["orders"]] == ["ORD-RPT"]
    assert (history["transfers"], history["inseminations"], history["embryos_in_storage"]) == (2, 1, 1)
    assert [(r["number"], r["format"], r["order"], r["produced_by"], r["release"]) for r in history["reports"]] == [
        (2, "csv", "ORD-RPT", "admin", VERSION), (1, "pdf", None, "admin", VERSION)]  # newest first
    assert all(r["sent_at"] is None for r in history["reports"])

    # The records change after the report: the kept copy is still the report as produced, byte for byte.
    rec["own"].pc1_result = "Open"
    db_session.flush()
    again = _ok(client.get(f"/reports/kept/{first['report_id']}", headers=h, params={"delivery": "json"}))
    assert base64.b64decode(again["content_base64"]) == content and again["filename"] == first["filename"]
    fresh = _ok(client.get(f"/reports/client/{a}", headers=h, params={"format": "pdf", "delivery": "json"}))
    assert fresh["number"] == 3 and fresh["sha256"] != first["sha256"]


def test_fr10_15_sending_is_recorded_once_with_to_whom_and_by_whom(client, auth_headers, db_session, admin_org_id):
    h, rec = auth_headers, _setup(db_session, admin_org_id)
    produced = _ok(client.get(f"/reports/client/{rec['a'].client_id}", headers=h, params={"delivery": "json"}))
    path = f"/reports/kept/{produced['report_id']}/sent"
    assert client.post(path, headers=h, json={"sent_to": ""}).status_code == 422
    sent = _ok(client.post(path, headers=h, json={"sent_to": "farm.manager@example.org"}))
    assert (sent["sent_to"], sent["sent_by"]) == ("farm.manager@example.org", "admin") and sent["sent_at"]
    again = client.post(path, headers=h, json={"sent_to": "someone else"})
    assert again.status_code == 409 and "already recorded as sent" in again.json()["detail"]
    stored = db_session.get(ClientReport, produced["report_id"])
    db_session.refresh(stored)
    assert stored.sent_to == "farm.manager@example.org"


def test_fr10_15_reports_are_the_administrators_and_the_organizations_own(client, auth_headers, db_session,
                                                                          admin_org_id):
    rec = _setup(db_session, admin_org_id)
    produced = _ok(client.get(f"/reports/client/{rec['a'].client_id}", headers=auth_headers,
                              params={"delivery": "json"}))
    add_user(db_session, admin_org_id, "hist_vet", "veterinarian")
    vet = headers(login(client, "hist_vet"))
    assert client.get(f"/reports/kept/{produced['report_id']}", headers=vet).status_code == 403
    assert client.get(f"/reports/client/{rec['a'].client_id}/history", headers=vet).status_code == 403
    other_org = add_organization(db_session, "history-other")
    add_user(db_session, other_org.organization_id, "hist_admin", "admin")
    outsider = headers(login(client, "hist_admin"))
    assert client.get(f"/reports/kept/{produced['report_id']}", headers=outsider).status_code == 404
