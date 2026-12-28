"""Chapter 5 (100% report): the planned cases no earlier test checked, phase by phase.

Every other case of the chapter is checked by a test that already existed; the tables in
`.work/report/Chapter5_Test_Results.md` name it. Each test here is named for the chapter's IDs
(``test_unit2_6_...``, ``test_st09_...``). A case the system does not meet yet is a strict expected failure naming its
defect, so it fails the run the day it is fixed, until the marker is removed.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.api.dashboard import _paired_rate, _rate
from app.models.donor import Donor
from app.schemas.embryo import EmbryoCreate
from app.schemas.prediction import PredictionInput
from app.schemas.vet import RecipientEvaluationCreate
from app.services import matching
from app.services.outcome_counts import first_check
from tests.acceptance.test_sds_test_plan import _h, _ok, _pc, _recipient, _transfer
from tests.et_numbers import next_et_number
from tests.regression.test_matching import DAY, Model, herd, vet  # noqa: F401  (fixtures)

pytestmark = pytest.mark.acceptance
TODAY = dt.date.today()


def _pc1(result):
    return SimpleNamespace(pc1_result=result, follow_up_lost_on=None)


# ── Unit 2: transfer and evaluation input ────────────────────────────────────

def test_unit2_6_bcs_outside_its_range_is_refused():
    """Unit 2.6 · BCS is 1 to 5 (quarter points) on an evaluation and on an estimate's input."""
    for bad in (Decimal("0.5"), Decimal("5.25"), Decimal("6")):
        with pytest.raises(ValidationError):
            RecipientEvaluationCreate(evaluation_date=TODAY, body_condition_score=bad)
    with pytest.raises(ValidationError):
        PredictionInput(cl_measure_mm=18, embryo_stage=7, bc_score=6)
    assert RecipientEvaluationCreate(evaluation_date=TODAY, body_condition_score=Decimal("3.25")).body_condition_score == Decimal("3.25")


# ── Unit 3: laboratory stages ────────────────────────────────────────────────

def test_unit3_5_an_unsupported_stage_is_refused():
    """Unit 3.5 · An embryo's IETS stage is 1 to 9."""
    for bad in (0, 10):
        with pytest.raises(ValidationError, match="between 1 and 9"):
            EmbryoCreate(origin="Brought in", stage=bad)
    assert EmbryoCreate(origin="Brought in", stage=7).stage == 7


# ── Unit 4: embryo availability ──────────────────────────────────────────────

def test_unit4_4_a_voided_embryo_leaves_the_lists_and_cannot_be_transferred(client, auth_headers):
    """Unit 4.4 · A voided embryo is kept but left out of the list, and a transfer cannot use it."""
    made = client.post("/embryos/", headers=auth_headers,
                       json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Transferable", "fresh_or_frozen": "Fresh"})
    assert made.status_code == 201, made.text
    embryo_id = made.json()["embryo_id"]
    assert client.delete(f"/embryos/{embryo_id}", headers=auth_headers, params={"reason": "entered twice"}).status_code == 204
    listed = client.get("/embryos/", headers=auth_headers, params={"page_size": 100}).json()["items"]
    assert embryo_id not in [e["embryo_id"] for e in listed]
    cow = client.post("/recipients/", headers=auth_headers, json={"tag_id": f"CH5-V-{next_et_number()}"}).json()["recipient_id"]
    refused = client.post("/transfers/", headers=auth_headers, json={
        "et_number": next_et_number(), "et_date": TODAY.isoformat(), "embryo_id": embryo_id, "recipient_id": cow})
    assert refused.status_code in (404, 409, 422), refused.text


# ── Unit 5: the estimate's model ─────────────────────────────────────────────

def test_unit5_5_and_bt13_no_model_gives_a_controlled_answer(client, auth_headers, monkeypatch):
    """Unit 5.5, BT-13 · With no model file the estimate answers 503 with a fixed message, not a crash."""
    def missing():
        raise FileNotFoundError("C:/secret/path/model.joblib")
    monkeypatch.setattr("ml.predict.get_predictor", missing)
    r = client.post("/predict/pregnancy", headers=auth_headers,
                    json={"cl_measure_mm": 18, "embryo_stage": 7, "embryo_grade": 1, "protocol_name": "CIDR", "heat_day": 7})
    assert r.status_code == 503, r.text
    assert "not available" in r.json()["detail"].lower() and "secret" not in r.text


# ── Unit 6: images ───────────────────────────────────────────────────────────

def test_unit6_3_a_corrupted_image_is_refused_without_a_server_error(client, auth_headers):
    """Unit 6.3 · Bytes that start like a JPEG but are not one are refused (400), never a 500."""
    broken = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 8
    r = client.post("/grade/embryo", headers=auth_headers, files={"image": ("broken.jpg", broken, "image/jpeg")})
    assert r.status_code == 400, r.text


def test_unit6_4_a_blastocyst_image_gives_the_36_measurements_the_grader_was_fitted_on():
    """Unit 6.4 · A supported image gives one finite value per morphometric feature, in the model's order."""
    import math
    from pathlib import Path

    from ml.grading.morphometrics import FEATURE_NAMES, extract_features_from_bytes

    image = Path(__file__).resolve().parents[3] / "docs" / "Blastocystimages" / "Blastocyst images" / "blq1.jpg"
    if not image.exists():
        pytest.skip("blastocyst images are not unpacked (docs/RUNNING.md §9)")
    features = extract_features_from_bytes(image.read_bytes())
    values = list(features.values()) if isinstance(features, dict) else list(features)
    assert len(FEATURE_NAMES) == 36 and len(values) == 36
    assert all(math.isfinite(float(v)) for v in values)


# ── Unit 7: analytics calculations ───────────────────────────────────────────

def test_unit7_1_thirty_pregnant_seventy_open_is_thirty_percent():
    """Unit 7.1 · 30 pregnant and 70 open: the PC1 rate is 30%."""
    counts = first_check([_pc1("Pregnant")] * 30 + [_pc1("Open")] * 70)
    assert (counts["pregnant"], counts["with_result"], counts["rate"]) == (30, 100, 0.3)


def test_unit7_2_unconfirmed_outcomes_are_left_out_of_the_denominator():
    """Unit 7.2 · 10 transfers with no result and 5 rechecks change neither the denominator nor the rate."""
    counts = first_check([_pc1("Pregnant")] * 30 + [_pc1("Open")] * 70 + [_pc1(None)] * 10 + [_pc1("Recheck")] * 5)
    assert (counts["with_result"], counts["awaiting"], counts["recheck"], counts["rate"]) == (100, 10, 5, 0.3)


def test_unit7_3_twenty_embryos_from_one_hundred_is_twenty_percent(client, auth_headers):
    """Unit 7.3 · 20 blastocysts from 100 is 20%, on the dashboard's lab rate and on an IVF batch."""
    assert _paired_rate([SimpleNamespace(blastocysts=20, cleaved_embryos=100)], "blastocysts", "cleaved_embryos") == 20.0
    donor = client.post("/donors/", headers=auth_headers, json={"tag_id": "CH5-RATE"}).json()["donor_id"]
    opu = client.post("/opu-sessions/", headers=auth_headers, json={"donor_id": donor, "opu_date": "2026-01-15",
                                                                    "oocytes_recovered": 120}).json()["opu_id"]
    ivm = client.post(f"/lab/opu-sessions/{opu}/ivm-batches", headers=auth_headers,
                      json={"ivm_date": "2026-01-15", "oocytes_in": 110, "mature_oocytes_out": 100}).json()["ivm_batch_id"]
    batch = client.post("/ivf-batches/", headers=auth_headers, json={
        "opu_id": opu, "ivm_batch_id": ivm, "ivf_date": "2026-01-16", "oocytes_used": 100, "mature_oocytes": 100,
        "cleaved_embryos": 60, "blastocysts": 20})
    assert batch.status_code == 201, batch.text
    assert batch.json()["blastocyst_rate"] == 0.2


def test_unit7_4_an_empty_set_gives_no_rate_and_no_error():
    """Unit 7.4 · Nothing to count gives None ("no data"), never a division by zero or 0%."""
    assert first_check([])["rate"] is None
    assert _rate(0, 0) is None and _rate(None, None) is None
    assert _paired_rate([], "blastocysts", "cleaved_embryos") is None


# ── Unit 9: the literature assistant ─────────────────────────────────────────

def test_unit9_2_an_empty_question_is_refused(client, auth_headers):
    """Unit 9.2 · An empty question is a validation error (422)."""
    for question in ("", "  "):
        assert client.post("/literature/query", headers=auth_headers, json={"question": question}).status_code == 422


# ── Unit 10: reports ─────────────────────────────────────────────────────────

def test_unit10_1_a_report_with_a_valid_date_range_is_produced(client, auth_headers):
    """Unit 10.1 · A start before its end is accepted."""
    r = client.get("/reports/export/transfers", headers=auth_headers,
                   params={"date_from": "2026-01-01", "date_to": "2026-12-01", "format": "json"})
    assert r.status_code == 200, r.text


def test_unit10_2_a_report_whose_start_is_after_its_end_is_refused(client, auth_headers):
    """Unit 10.2 · A start after the end is a validation error (DEF-04, fixed in Phase 8), for every format."""
    for fmt in ("json", "csv", "pdf"):
        r = client.get("/reports/export/transfers", headers=auth_headers,
                       params={"date_from": "2026-12-01", "date_to": "2026-01-01", "format": fmt})
        assert r.status_code == 422 and r.json()["detail"] == "The date range ends before it starts.", (fmt, r.text)
    same_day = client.get("/reports/export/transfers", headers=auth_headers,
                          params={"date_from": "2026-01-01", "date_to": "2026-01-01", "format": "json"})
    assert same_day.status_code == 200, same_day.text


# ── Unit 11: matching ────────────────────────────────────────────────────────

def test_unit11_2_a_sold_recipient_is_left_out_of_matching_with_the_reason(client, vet, herd, db_session):  # noqa: F811
    """Unit 11.2 · A recipient recorded Sold or moved is not in the pool, and the list says why."""
    version = client.get(f"/recipients/{herd['M-15']}", headers=vet).json()["version"]
    sold = client.post(f"/recipients/{herd['M-15']}/status", headers=vet, params={"version": version},
                       json={"status": "Sold or moved", "status_date": TODAY.isoformat(), "reason": "sold to a client"})
    assert sold.status_code == 200, sold.text
    found = client.get("/matching/candidates", headers=vet, params={"embryo_id": herd["embryo"], "on_date": DAY}).json()
    assert "M-15" not in [r["tag"] for r in found["eligible"]]
    assert "sold or moved" in {r["tag"]: r["reason"] for r in found["left_out"]}["M-15"].lower()


def test_unit11_3_a_transferred_embryo_is_not_matched(client, vet, herd, monkeypatch):  # noqa: F811
    """Unit 11.3 · Once the embryo is transferred, matching refuses it (409)."""
    monkeypatch.setattr(matching, "serving_model", lambda: Model())
    done = client.post("/transfers/", headers=vet, json={"et_number": next_et_number(), "et_date": TODAY.isoformat(),
                                                         "embryo_id": herd["embryo"], "recipient_id": herd["M-15"]})
    assert done.status_code == 201, done.text
    assert client.get("/matching/candidates", headers=vet, params={"embryo_id": herd["embryo"], "on_date": DAY}).status_code == 409
    assert herd["embryo"] not in [e["embryo_id"] for e in client.get("/matching/embryos", headers=vet).json()]


# ── Security ─────────────────────────────────────────────────────────────────

INJECTION = "X'; DROP TABLE donors; --"


def test_st09_sql_injection_text_is_stored_as_text_and_runs_nothing(client, auth_headers, db_session):
    """ST-09 · Text written like SQL is kept as text; the tables stay and a search with it finds nothing extra."""
    before = db_session.query(Donor).count()
    made = client.post("/donors/", headers=auth_headers, json={"tag_id": INJECTION})
    assert made.status_code == 201, made.text
    assert client.get(f"/donors/{made.json()['donor_id']}", headers=auth_headers).json()["tag_id"] == INJECTION
    assert db_session.query(Donor).count() == before + 1
    found = client.get("/transfers/", headers=auth_headers, params={"search": "' OR '1'='1"})
    assert found.status_code == 200 and found.json()["total"] == 0


def test_st10_script_markup_is_kept_as_plain_text_in_json(client, auth_headers):
    """ST-10 (API side) · Markup is stored as written and served only as JSON text, never as a page."""
    markup = "<script>alert(1)</script>"
    made = client.post("/donors/", headers=auth_headers, json={"tag_id": "CH5-XSS", "notes": markup})
    assert made.status_code == 201, made.text
    read = client.get(f"/donors/{made.json()['donor_id']}", headers=auth_headers)
    assert read.headers["content-type"].startswith("application/json")
    assert read.json()["notes"] == markup


# ══════════════════════════════════════════════════════════════════════════
# Phase 2: integration and functional cases through the API
# ══════════════════════════════════════════════════════════════════════════

def test_ft31_a_laboratory_record_missing_its_required_date_is_refused(client, auth_headers):
    """FT-31 · An OPU session or an IVF batch without its date is a validation error (422)."""
    donor = _ok(client.post("/donors/", headers=auth_headers, json={"tag_id": "CH5-FT31"}), 201)["donor_id"]
    assert client.post("/opu-sessions/", headers=auth_headers, json={"donor_id": donor}).status_code == 422
    opu = _ok(client.post("/opu-sessions/", headers=auth_headers, json={"donor_id": donor, "opu_date": TODAY.isoformat()}), 201)["opu_id"]
    assert client.post("/ivf-batches/", headers=auth_headers, json={"opu_id": opu, "oocytes_used": 5}).status_code == 422


def test_ft43_ft44_it18_it19_a_recipient_is_enrolled_and_a_scheduled_treatment_is_recorded(client, auth_headers):
    """FT-43, FT-44, IT-18, IT-19 · An enrolment carries its protocol's schedule; a treatment given marks its step done."""
    protocol = _ok(client.post("/protocols/", headers=auth_headers, json={"name": f"CH5-P-{next_et_number()}"}), 201)["protocol_id"]
    step = _ok(client.post(f"/vet/protocols/{protocol}/steps", headers=auth_headers,
                           json={"day_offset": 0, "step_name": "CIDR in", "drug_name": "CIDR"}), 201)["step_id"]
    cow = _ok(client.post("/recipients/", headers=auth_headers, json={"tag_id": f"CH5-E-{next_et_number()}"}), 201)["recipient_id"]
    enrolled = _ok(client.post("/vet/enrollments", headers=auth_headers,
                               json={"recipient_id": cow, "protocol_id": protocol, "start_date": TODAY.isoformat()}), 201)
    assert (enrolled["recipient_id"], enrolled["protocol_id"], enrolled["has_schedule"], enrolled["total_steps"], enrolled["completed_count"]) == \
        (cow, protocol, True, 1, 0)
    done = _ok(client.post(f"/vet/enrollments/{enrolled['enrollment_id']}/treatments", headers=auth_headers,
                           json={"step_id": step, "step_date": TODAY.isoformat()}), 201)
    assert done["completed_count"] == 1
    assert _ok(client.get(f"/vet/enrollments/{enrolled['enrollment_id']}", headers=auth_headers), 200)["completed_count"] == 1


def test_it30_an_open_result_is_counted_as_a_result_and_not_as_pregnant(client, db_session, admin_org_id):
    """IT-30 · Recording Open adds one to the open count and none to the pregnant count."""
    admin = _h(client, db_session, admin_org_id, "admin")
    _lab, vet, _chain, tr = _transfer(client, db_session, admin_org_id)
    before = _ok(client.get("/dashboard/charts", headers=admin), 200)["kpis"]
    _ok(_pc(client, vet, tr["transfer_id"], "Open"), 201)
    after = _ok(client.get("/dashboard/charts", headers=admin), 200)["kpis"]
    assert (after["open"], after["pregnant"]) == (before["open"] + 1, before["pregnant"])


def test_ft83_the_dashboard_follows_a_protocol_filter(client, db_session, admin_org_id):
    """FT-83 · Filtering the dashboard by a protocol counts only that protocol's transfers."""
    admin = _h(client, db_session, admin_org_id, "admin")
    vet = _h(client, db_session, admin_org_id, "veterinarian")
    chosen = _ok(client.post("/protocols/", headers=admin, json={"name": f"CH5-F-{next_et_number()}"}), 201)["protocol_id"]
    other = _ok(client.post("/protocols/", headers=admin, json={"name": f"CH5-G-{next_et_number()}"}), 201)["protocol_id"]
    for protocol in (chosen, other, other):
        _ok(client.post("/transfers/", headers=vet, json={"et_number": next_et_number(), "et_date": TODAY.isoformat(),
                                                          "recipient_id": _recipient(client, vet)["recipient_id"], "protocol_id": protocol}), 201)
    count = lambda pid: _ok(client.get("/dashboard/charts", headers=admin, params={"protocol_id": pid}), 200)["kpis"]["total_transfers"]  # noqa: E731
    assert (count(chosen), count(other)) == (1, 2)


def test_ft73_grading_without_an_image_is_refused(client, auth_headers):
    """FT-73 · A grading request with no image is a validation error (422), not a server error."""
    assert client.post("/grade/embryo", headers=auth_headers).status_code == 422


def test_it55_the_imported_records_are_what_the_dashboard_counts():
    """IT-55 (live, on the QA copy) · The dashboard's whole-programme counts equal the records in the database:
    the 931 imported transfers and whatever the checks added."""
    import os

    import httpx
    import psycopg2

    from app.services.pregnancy_results import OPEN, PREGNANT, normalize_pregnancy_result
    from tests.e2e.helpers import ADMIN_PASSWORD, BASE, MARKER, bearer, login

    dsn = os.environ.get("OVULITE_QA_DSN")
    if not (BASE and dsn and dsn.rstrip("/").endswith("/ovulite_qa")):
        pytest.skip("a live check: needs OVULITE_E2E_URL and OVULITE_QA_DSN naming the ovulite_qa copy")
    with httpx.Client(base_url=BASE, timeout=120) as http:
        admin = bearer(login(http, "admin", ADMIN_PASSWORD))
        users = http.get("/admin/users", headers=admin, params={"search": MARKER, "page_size": 100}).json()["items"]
        assert any(u["username"] == MARKER for u in users), "the backend is not on the QA copy"
        kpis = http.get("/dashboard/charts", headers=admin).json()["kpis"]
        listed = http.get("/transfers/", headers=admin, params={"page_size": 1}).json()["total"]
    with psycopg2.connect(dsn) as db, db.cursor() as cur:
        cur.execute("SELECT pc1_result, follow_up_lost_on FROM et_transfers WHERE voided_at IS NULL")
        rows = cur.fetchall()
    results = [normalize_pregnancy_result(r) for r, lost in rows if lost is None]
    assert kpis["total_transfers"] == listed == len(rows) >= 931
    assert (kpis["pregnant"], kpis["open"]) == (results.count(PREGNANT), results.count(OPEN))


def test_ft53_a_second_check_is_kept_as_the_follow_up_and_the_first_stays(client, auth_headers):
    """FT-53 · A second check is saved as the transfer's follow-up check, with its date and days after the transfer; the
    first result stays as it was. (Logged checks are rows of their own; pc2_* are the imported sheet's fields.)"""
    cow = _ok(client.post("/recipients/", headers=auth_headers, json={"tag_id": f"CH5-PC2-{next_et_number()}"}), 201)["recipient_id"]
    t = _ok(client.post("/transfers/", headers=auth_headers, json={
        "et_number": next_et_number(), "et_date": (TODAY - dt.timedelta(days=90)).isoformat(), "recipient_id": cow}), 201)
    path = f"/vet/transfers/{t['transfer_id']}/pregnancy-checks"
    first, second = (TODAY - dt.timedelta(days=60)).isoformat(), (TODAY - dt.timedelta(days=20)).isoformat()
    _ok(client.post(path, headers=auth_headers, json={"check_date": first, "result": "Pregnant"}), 201)
    _ok(client.post(path, headers=auth_headers, json={"check_date": second, "result": "Pregnant"}), 201)
    checks = sorted(_ok(client.get(path, headers=auth_headers), 200), key=lambda c: c["check_date"])
    assert [(c["check_date"], c["result"], c["days_post_transfer"]) for c in checks] == [(first, "Pregnant", 30), (second, "Pregnant", 70)]
    now = _ok(client.get(f"/transfers/{t['transfer_id']}", headers=auth_headers), 200)
    assert (now["pc1_result"], now["pc1_date"]) == ("Pregnant", first)


# ══════════════════════════════════════════════════════════════════════════
# Phase 3 · E2E-01: one case through the whole lifecycle (live, on the QA app)
# ══════════════════════════════════════════════════════════════════════════
# The browser journeys (frontend/e2e/journeys.mjs) do each step on a screen, but on records of their own. These steps
# follow ONE set of records from the animals to the report, through the running app on the QA copy, each signed in as
# the role the chapter names. Each step is a test; a step whose earlier step did not complete is skipped as blocked.
# E2E-09 (the estimate and its outcome in monitoring) and E2E-10 (a correction traced to the audit and the report)
# continue the same case.

E2E: dict = {}


def _need(*keys):
    missing = [k for k in keys if k not in E2E]
    if missing:
        pytest.skip(f"blocked: an earlier step did not complete ({', '.join(missing)})")
    return [E2E[k] for k in keys]


@pytest.fixture(scope="module")
def qa():
    """The QA app (OVULITE_E2E_URL, on the ovulite_qa copy) with a session per role; a skip anywhere else."""
    import uuid

    import httpx

    from tests.e2e.helpers import ADMIN_PASSWORD, BASE, MARKER, PASSWORD, STAFF, bearer, login

    if not BASE:
        pytest.skip("a live check: needs OVULITE_E2E_URL naming the QA app")
    http = httpx.Client(base_url=BASE, timeout=180)
    admin = bearer(login(http, "admin", ADMIN_PASSWORD))
    users = http.get("/admin/users", headers=admin, params={"search": MARKER, "page_size": 100}).json()["items"]
    assert any(u["username"] == MARKER for u in users), "the backend is not on the QA copy: nothing written"
    roles = {"admin": admin}
    for role, username in STAFF.items():
        if login(http, username).status_code != 200:
            _ok(http.post("/admin/users", headers=admin, json={"username": username, "password": PASSWORD, "role": role,
                                                               "email": f"{username}@ovulite-qa.org", "full_name": username}), 201)
        roles[role] = bearer(login(http, username))
    yield SimpleNamespace(http=http, tag=f"CH5-{uuid.uuid4().hex[:6].upper()}", **roles)
    http.close()


def test_e2e01_s01_the_administrator_signs_in_to_the_administrators_home(qa):
    me = _ok(qa.http.get("/auth/me", headers=qa.admin), 200)
    home = _ok(qa.http.get("/dashboard/home", headers=qa.admin), 200)
    assert me["role"] in ("admin", "organization_admin") and home["items"]


def test_e2e01_s02_donor_sire_and_recipient_records_are_kept(qa):
    donor = _ok(qa.http.post("/donors/", headers=qa.admin, json={"tag_id": f"{qa.tag}-D"}), 201)
    sire = _ok(qa.http.post("/sires/", headers=qa.admin, json={"name": f"{qa.tag}-S"}), 201)
    cow = _ok(qa.http.post("/recipients/", headers=qa.admin, json={"tag_id": f"{qa.tag}-R"}), 201)
    assert _ok(qa.http.get(f"/donors/{donor['donor_id']}", headers=qa.admin), 200)["tag_id"] == f"{qa.tag}-D"
    assert _ok(qa.http.get(f"/sires/{sire['sire_id']}", headers=qa.admin), 200)["name"] == f"{qa.tag}-S"
    assert _ok(qa.http.get(f"/recipients/{cow['recipient_id']}", headers=qa.admin), 200)["tag_id"] == f"{qa.tag}-R"
    E2E.update(donor=donor["donor_id"], sire=sire["sire_id"], recipient=cow["recipient_id"])


def test_e2e01_s03_the_embryologist_signs_in_to_the_laboratory(qa):
    assert _ok(qa.http.get("/auth/me", headers=qa.embryologist), 200)["role"] == "embryologist"
    assert _ok(qa.http.get("/opu-sessions/", headers=qa.embryologist, params={"page_size": 1}), 200)["total"] >= 0


def test_e2e01_s04_an_opu_session_keeps_its_donor_and_collection(qa):
    donor, = _need("donor")
    opu = _ok(qa.http.post("/opu-sessions/", headers=qa.veterinarian, json={  # DEC-178: the vet records the OPU
        "donor_id": donor, "opu_date": TODAY.isoformat(), "oocytes_recovered": 12}), 201)
    kept = _ok(qa.http.get(f"/opu-sessions/{opu['opu_id']}", headers=qa.embryologist), 200)
    assert (kept["donor_id"], kept["opu_date"], kept["oocytes_recovered"]) == (donor, TODAY.isoformat(), 12)
    E2E["opu"] = opu["opu_id"]


def test_e2e01_s05_an_ivm_batch_is_linked_to_its_session(qa):
    opu, = _need("opu")
    r = qa.http.post(f"/lab/opu-sessions/{opu}/ivm-batches", headers=qa.embryologist,
                     json={"ivm_date": TODAY.isoformat(), "oocytes_in": 10, "mature_oocytes_out": 8})
    ivm = _ok(r, 200, 201)
    assert (ivm["opu_id"], ivm["oocytes_in"], ivm["mature_oocytes_out"]) == (opu, 10, 8)
    E2E["ivm"] = ivm["ivm_batch_id"]


def test_e2e01_s06_an_ivf_batch_keeps_its_fertilization_and_semen(qa):
    opu, ivm, sire = _need("opu", "ivm", "sire")
    ivf = _ok(qa.http.post("/ivf-batches/", headers=qa.embryologist, json={
        "opu_id": opu, "ivm_batch_id": ivm, "ivf_date": TODAY.isoformat(), "oocytes_used": 8, "mature_oocytes": 8,
        "sire_id": sire, "semen_type": "Sexed", "sorted_sex": "Female", "semen_batch": "CH5-BATCH-1"}), 201)
    kept = _ok(qa.http.get(f"/ivf-batches/{ivf['ivf_batch_id']}", headers=qa.embryologist), 200)
    assert (kept["opu_id"], kept["ivm_batch_id"], kept["sire_id"], kept["semen_type"], kept["sorted_sex"], kept["semen_batch"]) == \
        (opu, ivm, sire, "Sexed", "Female", "CH5-BATCH-1")
    E2E["ivf"] = ivf["ivf_batch_id"]


def test_e2e01_s07_the_embryo_takes_its_lineage_from_the_batch(qa):
    ivf, opu, donor, sire = _need("ivf", "opu", "donor", "sire")
    embryo = _ok(qa.http.post("/embryos/", headers=qa.embryologist, json={
        "origin": "IVF", "ivf_batch_id": ivf, "stage": 7, "grade": 1, "fresh_or_frozen": "Fresh", "status": "Transferable"}), 201)
    kept = _ok(qa.http.get(f"/embryos/{embryo['embryo_id']}", headers=qa.embryologist), 200)
    assert (kept["ivf_batch_id"], kept["opu_id"], kept["donor_id"], kept["sire_id"]) == (ivf, opu, donor, sire)
    E2E["embryo"] = embryo["embryo_id"]


def test_e2e01_s08_s09_the_microscopy_image_is_kept_and_graded(qa):
    import hashlib
    from pathlib import Path

    embryo, = _need("embryo")
    image = Path(__file__).resolve().parents[3] / "docs" / "Blastocystimages" / "Blastocyst images" / "blq1.jpg"
    if not image.exists():
        pytest.skip("blocked: the blastocyst images are not unpacked (docs/RUNNING.md §9)")
    content = image.read_bytes()
    r = qa.http.post(f"/grade/embryo/{embryo}", headers=qa.embryologist, files={"image": ("blq1.jpg", content, "image/jpeg")})
    if r.status_code == 503:
        pytest.skip("blocked: no grading model on the QA app")
    graded = _ok(r, 200, 201)
    # Step 8: the image accepted and kept, the measured bytes named; step 9: the answer kept with its model.
    assert graded["image_id"] and graded["image_sha256"] == hashlib.sha256(content).hexdigest()
    assert graded["embryo_id"] == embryo and graded["answer"] in ("poor", "usable") and graded["model_version"]
    assert _ok(qa.http.get(f"/embryos/{embryo}", headers=qa.embryologist), 200)["grade"] == 1  # never written over
    E2E["grading"] = graded["answer"]


def test_e2e01_s10_the_veterinarian_signs_in_with_no_laboratory_work(qa):
    assert _ok(qa.http.get("/auth/me", headers=qa.veterinarian), 200)["role"] == "veterinarian"
    assert qa.http.get("/ivf-batches/", headers=qa.veterinarian).status_code == 403  # the OPU is the vet's since DEC-178


def test_e2e01_s11_the_recipient_evaluation_is_kept(qa):
    cow, = _need("recipient")
    body = {"evaluation_date": TODAY.isoformat(), "cl_present": True, "cl_side": "Left", "cl_diameter_mm": "18",
            "body_condition_score": "3.25", "progesterone_ng_ml": "4.5", "eligibility": "Excellent"}
    made = _ok(qa.http.post(f"/vet/recipients/{cow}/evaluations", headers=qa.veterinarian, json=body), 201)
    kept = [e for e in _ok(qa.http.get(f"/vet/recipients/{cow}/evaluations", headers=qa.veterinarian), 200)
            if e["evaluation_id"] == made["evaluation_id"]]
    assert len(kept) == 1 and kept[0]["eligibility"] == "Excellent" and float(kept[0]["body_condition_score"]) == 3.25
    E2E["evaluation"] = made["evaluation_id"]


def test_e2e01_s12_the_synchronization_protocol_is_assigned_and_its_treatment_recorded(qa):
    cow, = _need("recipient")
    protocol = _ok(qa.http.post("/protocols/", headers=qa.veterinarian, json={"name": f"{qa.tag}-SYNC"}), 201)
    step = _ok(qa.http.post(f"/vet/protocols/{protocol['protocol_id']}/steps", headers=qa.veterinarian,
                            json={"day_offset": 0, "step_name": "CIDR in", "drug_name": "CIDR"}), 201)
    enrolled = _ok(qa.http.post("/vet/enrollments", headers=qa.veterinarian, json={
        "recipient_id": cow, "protocol_id": protocol["protocol_id"], "start_date": TODAY.isoformat()}), 201)
    done = _ok(qa.http.post(f"/vet/enrollments/{enrolled['enrollment_id']}/treatments", headers=qa.veterinarian,
                            json={"step_id": step["step_id"], "step_date": TODAY.isoformat()}), 201)
    assert (done["recipient_id"], done["total_steps"], done["completed_count"]) == (cow, 1, 1)
    E2E.update(protocol=protocol["protocol_id"], protocol_name=f"{qa.tag}-SYNC", enrollment=enrolled["enrollment_id"])


def test_e2e01_s13_matching_lists_the_recipient_and_ranks_only_with_a_model_that_beats_chance(qa):
    embryo, cow = _need("embryo", "recipient", "evaluation")[:2]
    status = _ok(qa.http.get("/matching/status", headers=qa.veterinarian), 200)
    pool = _ok(qa.http.get("/matching/candidates", headers=qa.veterinarian,
                           params={"embryo_id": embryo, "on_date": TODAY.isoformat()}), 200)
    mine = [c for c in pool["eligible"] if c["recipient_id"] == cow]
    assert len(mine) == 1 and mine[0]["evaluation"]["current"] and mine[0]["evaluation"]["eligibility"] == "Excellent"
    r = qa.http.post("/matching/recommendations", headers=qa.veterinarian,
                     json={"embryo_id": embryo, "planned_for": TODAY.isoformat(), "recipient_ids": [cow]})
    if status["available"]:
        ranked = _ok(r, 201)["ranked"]
        assert [x["recipient_id"] for x in ranked] == [cow]
        E2E["matching"] = "ranked"
    else:
        # The served model does no better than chance: no ranking, and the reason is given (FR11.12, DEC-152).
        assert 400 <= r.status_code < 500 and status["reason"]
        E2E["matching"] = f"withheld: {status['reason']}"


def test_e2e01_s14_the_estimate_is_shown_as_experimental_with_its_limits(qa):
    name, = _need("protocol_name")
    r = qa.http.post("/predict/pregnancy", headers=qa.veterinarian, json={
        "cl_measure_mm": 18, "embryo_stage": 7, "embryo_grade": 1, "cl_side": "Left", "fresh_or_frozen": "Fresh",
        "heat_day": 7, "bc_score": 3.25, "protocol_name": name})
    if r.status_code == 503:
        pytest.skip("blocked: no pregnancy model on the QA app")
    estimate = _ok(r, 200)
    assert estimate["experimental"] is True and estimate["evaluation_note"]
    assert (estimate["confidence_lower"], estimate["confidence_upper"]) == (None, None)
    E2E["estimate"] = estimate["probability"]
    E2E["kpis_before"] = _ok(qa.http.get("/dashboard/charts", headers=qa.admin), 200)["kpis"]


def test_e2e01_s15_the_transfer_associates_the_embryo_and_the_recipient(qa):
    embryo, cow, protocol, enrollment = _need("embryo", "recipient", "protocol", "enrollment", "kpis_before")[:4]
    et = next_et_number()
    t = _ok(qa.http.post("/transfers/", headers=qa.veterinarian, json={
        "et_number": et, "et_date": TODAY.isoformat(), "embryo_id": embryo, "recipient_id": cow, "protocol_id": protocol,
        "cl_measure_mm": 18, "cl_side": "Left", "bc_score": 3.25, "heat_day": 7}), 201)
    kept = _ok(qa.http.get(f"/transfers/{t['transfer_id']}", headers=qa.veterinarian), 200)
    assert (kept["et_number"], kept["embryo_id"], kept["recipient_id"]) == (et, embryo, cow)
    assert _ok(qa.http.get(f"/embryos/{embryo}", headers=qa.veterinarian), 200)["status"] == "Transferred"
    cycle = _ok(qa.http.get(f"/vet/enrollments/{enrollment}", headers=qa.veterinarian), 200)
    assert (cycle["outcome"], cycle["transfer_id"]) == ("Transferred", t["transfer_id"])
    E2E.update(transfer=t["transfer_id"], et=et)


def test_e2e09_a_the_estimate_for_the_transfer_is_kept_as_the_one_that_counts(qa):
    tid, = _need("transfer")
    found = _ok(qa.http.get(f"/predict/transfer-inputs/{tid}", headers=qa.veterinarian), 200)
    assert not found["refusal"], found["refusal"]
    estimate = _ok(qa.http.post("/predict/pregnancy", headers=qa.veterinarian, json={**found["inputs"], "transfer_id": tid}), 200)
    assert (estimate["state"], estimate["is_retrospective"]) == ("Exploratory", False)
    E2E["monitoring_before"] = _ok(qa.http.get("/predict/monitoring", headers=qa.admin), 200)
    used = _ok(qa.http.patch(f"/predict/{estimate['prediction_id']}/selection", headers=qa.veterinarian, json={"selected": True}), 200)
    assert used["state"] == "Used"
    E2E["prediction"] = estimate["prediction_id"]


def test_e2e01_s16_the_pregnancy_outcome_updates_the_case_and_the_recipient(qa):
    tid, cow = _need("transfer", "recipient")
    _ok(qa.http.post(f"/vet/transfers/{tid}/pregnancy-checks", headers=qa.veterinarian,
                     params={"confirm_early_check": True},  # a check on the transfer's day, confirmed (DEC-206)
                     json={"check_date": TODAY.isoformat(), "result": "Pregnant"}), 201)
    assert _ok(qa.http.get(f"/transfers/{tid}", headers=qa.veterinarian), 200)["pc1_result"] == "Pregnant"
    # Recorded pregnant, she is held: another embryo for her is refused, naming the transfer.
    again = qa.http.post("/transfers/", headers=qa.veterinarian, json={
        "et_number": next_et_number(), "et_date": TODAY.isoformat(), "recipient_id": cow})
    assert again.status_code == 409
    E2E["checked"] = True


def test_e2e09_b_the_outcome_entered_on_the_estimate_reaches_monitoring(qa):
    """The check on the transfer does not fill its estimate's outcome: by design that is entered on the estimate
    (Recent Pregnancy Predictions; `corrections.follow_outcome()` only carries a corrected result). Once entered,
    monitoring counts it."""
    before, _, prediction = _need("monitoring_before", "checked", "prediction")
    after_check = _ok(qa.http.get("/predict/monitoring", headers=qa.admin), 200)
    assert after_check["predictions_used"] == before["predictions_used"] + 1
    assert (after_check["resolved"], after_check["awaiting_outcome"]) == (before["resolved"], before["awaiting_outcome"] + 1)
    _ok(qa.http.patch(f"/predict/{prediction}/outcome", headers=qa.veterinarian, json={"actual_outcome": "Pregnant"}), 200)
    after = _ok(qa.http.get("/predict/monitoring", headers=qa.admin), 200)
    assert (after["resolved"], after["pregnant"], after["awaiting_outcome"]) == \
        (before["resolved"] + 1, before["pregnant"] + 1, before["awaiting_outcome"])


def test_e2e01_s17_the_dashboard_counts_the_transfer_and_its_pregnancy(qa):
    before, = _need("kpis_before", "checked")[:1]
    after = _ok(qa.http.get("/dashboard/charts", headers=qa.admin), 200)["kpis"]
    assert (after["total_transfers"], after["pregnant"], after["open"]) == \
        (before["total_transfers"] + 1, before["pregnant"] + 1, before["open"])


def _export_rows(qa):
    import json

    r = qa.http.get("/reports/export/transfers", headers=qa.admin, params={
        "format": "json", "date_from": TODAY.isoformat(), "date_to": TODAY.isoformat()})
    assert r.status_code == 200, r.text
    return json.loads(r.content)["rows"]


def test_e2e01_s18_the_report_holds_the_case(qa):
    et, = _need("et", "checked")[:1]
    rows = [row for row in _export_rows(qa) if row.get("et_number") == et]
    assert len(rows) == 1, f"ET {et} not in the report once"
    values = {str(v) for v in rows[0].values()}
    assert {f"{qa.tag}-R", f"{qa.tag}-D", f"{qa.tag}-S", "Pregnant"} <= values, rows[0]


def test_e2e01_s19_the_audit_trail_keeps_the_case_and_its_chain_is_intact(qa):
    tid, embryo = _need("transfer", "embryo")

    def events(kind, key):
        page = _ok(qa.http.get("/audit/events", headers=qa.admin, params={"target_type": kind, "since_days": 1, "page_size": 200}), 200)
        return {e["event_type"] for e in page["items"] if e["target_id"] == str(key)}
    assert events("et_transfer", tid) and events("embryo", embryo)
    assert _ok(qa.http.get("/audit/verify", headers=qa.admin), 200)["intact"] is True


def test_e2e01_s20_the_reopened_case_shows_its_whole_history(qa):
    tid, = _need("transfer", "checked")[:1]
    history = _ok(qa.http.get(f"/case-timeline/{tid}/timeline", headers=qa.admin), 200)["events"]
    kinds = [e["kind"] for e in history]
    for kind in ("opu", "ivm", "ivf", "transfer", "pregnancy_check"):
        assert kind in kinds, kinds
    assert kinds.index("opu") < kinds.index("ivf") < kinds.index("transfer") < kinds.index("pregnancy_check")
    case = qa.http.get(f"/cases/{tid}", headers=qa.admin)
    assert case.status_code == 200 and all(x in case.text for x in (f"{qa.tag}-D", f"{qa.tag}-S", f"{qa.tag}-R"))


def test_e2e10_a_correction_is_traced_to_the_audit_and_the_report(qa):
    tid, old = _need("transfer", "et", "checked")[:2]
    current = _ok(qa.http.get(f"/transfers/{tid}", headers=qa.veterinarian), 200)
    new = next_et_number()
    refused = qa.http.put(f"/transfers/{tid}", headers=qa.veterinarian, params={"version": current["version"]}, json={"et_number": new})
    assert refused.status_code == 422 and "correction_reason_required" in refused.text
    _ok(qa.http.put(f"/transfers/{tid}", headers=qa.veterinarian, json={"et_number": new},
                    params={"version": current["version"], "reason": "Chapter 5 E2E-10: the sheet's number was mistyped"}), 200)
    items = _ok(qa.http.get("/corrections/", headers=qa.admin, params={"transfer_id": tid}), 200)["items"]
    assert any(str(old) in str(i) and str(new) in str(i) and "mistyped" in str(i) for i in items), items
    ets = [row.get("et_number") for row in _export_rows(qa)]
    assert new in ets and old not in ets


# ══════════════════════════════════════════════════════════════════════════
# Phase 4 · Performance (5.9, PT-01 to PT-10), live on the QA app. Each case first times its operation one request at a
# time, from sending to the last byte of the answer; the document's limit must hold for 95% of the requests (the rule
# of scripts/measure_performance.py). PT-10 then runs that script's workload (30 staff, 100 viewers, the public page),
# and the cases measured in it are judged again under that load. The times go into the JUnit report (`timings`).

PT_LOAD: dict = {}


def _clock(record_property, case, limit, calls):
    """Run each (label, call) in turn; every answer must be 2xx. Returns the summary also kept in the JUnit report."""
    import json
    import math
    import statistics
    import time

    times = []
    for label, call in calls:
        start = time.perf_counter()
        r = call()
        elapsed = time.perf_counter() - start
        assert 200 <= r.status_code < 300, (label, r.status_code, r.text[:300])
        times.append((label, round(elapsed, 4)))
    seconds = sorted(s for _, s in times)
    within = sum(s <= limit for s in seconds)
    summary = {"case": case, "how": "alone", "limit_s": limit, "n": len(seconds), "within": within,
               "median_s": round(statistics.median(seconds), 3),
               "p95_s": seconds[min(len(seconds) - 1, math.ceil(0.95 * len(seconds)) - 1)],
               "max_s": seconds[-1], "requests": times}
    record_property("timings", json.dumps(summary))
    assert within >= 0.95 * len(seconds), summary
    return summary


def _from(qa, n):
    """Headers of a person at an address of their own: the per-address limits (SEC-12) apply to each as to people."""
    return {"X-Forwarded-For": f"10.66.4.{n}"}


def test_pt01_a_sign_in_answers_within_2_seconds(qa, record_property):
    from tests.e2e.helpers import ADMIN_PASSWORD, PASSWORD, STAFF

    people = [("admin", ADMIN_PASSWORD)] + [(u, PASSWORD) for u in STAFF.values()]
    _clock(record_property, "PT-01", 2.0, [
        (f"POST /auth/login {u}", lambda u=u, p=p, i=i: qa.http.post("/auth/login", data={"username": u, "password": p},
                                                                     headers=_from(qa, 10 + i % 4)))
        for i, (u, p) in enumerate(people * 5)])


def test_pt02_an_animal_record_opens_within_2_seconds(qa, record_property):
    h = {**qa.admin, **_from(qa, 20)}
    ids = {kind: [row[key] for row in _ok(qa.http.get(f"/{kind}/", headers=h, params={"page_size": 4}), 200)["items"]]
           for kind, key in (("recipients", "recipient_id"), ("donors", "donor_id"), ("sires", "sire_id"),
                             ("transfers", "transfer_id"), ("embryos", "embryo_id"))}
    _clock(record_property, "PT-02", 2.0, [
        (f"GET /{kind}/{i}", lambda kind=kind, i=i: qa.http.get(f"/{kind}/{i}", headers=h))
        for kind, found in ids.items() for i in found])


def test_pt03_a_reproductive_record_is_created_within_3_seconds(qa, record_property):
    h = {**qa.admin, **_from(qa, 30)}  # DEC-178: the OPU is recorded by the vet or an administrator
    donor = _ok(qa.http.post("/donors/", headers=h, json={"tag_id": f"{qa.tag}-PT03"}), 201)["donor_id"]
    _clock(record_property, "PT-03", 3.0, [
        (f"POST /opu-sessions/ day -{d}", lambda d=d: qa.http.post("/opu-sessions/", headers=h, json={
            "donor_id": donor, "opu_date": (TODAY - dt.timedelta(days=d)).isoformat(), "oocytes_recovered": 5 + d % 7}))
        for d in range(1, 21)])


def test_pt05_an_estimate_is_given_within_5_seconds(qa, record_property):
    h, reading = {**qa.veterinarian, **_from(qa, 50)}, {**qa.veterinarian, **_from(qa, 51)}
    transfers = _ok(qa.http.get("/transfers/", headers=reading, params={"page_size": 100}), 200)["items"]
    inputs = []
    for t in transfers:
        answer = _ok(qa.http.get(f"/predict/transfer-inputs/{t['transfer_id']}", headers=reading), 200)
        values = {k: v for k, v in (answer.get("inputs") or {}).items() if v is not None}
        if not answer.get("refusal") and len(answer.get("missing_key_inputs", [])) <= 2 \
                and "cl_measure_mm" in values and "embryo_stage" in values:
            inputs.append({**values, "transfer_id": t["transfer_id"]})
        if len(inputs) == 20:
            break
    assert len(inputs) == 20, f"only {len(inputs)} recorded transfers carry an estimate's inputs"
    summary = _clock(record_property, "PT-05", 5.0, [
        (f"POST /predict/pregnancy for transfer {x['transfer_id']}", lambda x=x: qa.http.post("/predict/pregnancy", headers=h, json=x))
        for x in inputs])
    assert summary["n"] == 20


def test_pt06_an_image_is_graded_within_5_seconds(qa, record_property):
    from pathlib import Path

    folder = Path(__file__).resolve().parents[3] / "docs" / "Blastocystimages" / "Blastocyst images"
    images = sorted(folder.glob("*.jpg"))[:10]
    if not images:
        pytest.skip("blocked: the blastocyst images are not unpacked (docs/RUNNING.md §9)")
    h = {**qa.embryologist, **_from(qa, 60)}
    _clock(record_property, "PT-06", 5.0, [
        (f"POST /grade/embryo {p.name}", lambda p=p: qa.http.post("/grade/embryo", headers=h,
                                                                  files={"image": (p.name, p.read_bytes(), "image/jpeg")}))
        for p in images])


def test_pt07_the_transfers_report_is_produced_within_10_seconds(qa, record_property):
    h = {**qa.admin, **_from(qa, 70)}
    rows = _ok(qa.http.get("/transfers/", headers=h, params={"page_size": 1}), 200)["total"]
    summary = _clock(record_property, "PT-07", 10.0, [
        (f"GET /reports/export/transfers {fmt} (every transfer: {rows})",
         lambda fmt=fmt: qa.http.get("/reports/export/transfers", headers=h, params={"format": fmt}))
        for fmt in ("csv", "pdf") * 5])
    assert summary["n"] == 10 and rows >= 931


def test_pt08_a_quality_control_run_completes_within_15_seconds(qa, record_property):
    h = {**qa.admin, **_from(qa, 80)}
    first = _ok(qa.http.post("/qc/run", headers=h), 200)
    # Representative data: the whole programme, every month it holds; a run with too few months would stop at once.
    assert first["stopped"] is False and first["summary"]["total_records"] >= 931, first["summary"]
    _clock(record_property, "PT-08", 15.0, [("POST /qc/run", lambda: qa.http.post("/qc/run", headers=h)) for _ in range(5)])


def test_pt09_a_the_cited_answer_is_given_within_30_seconds(qa, record_property):
    h = {**qa.researcher, **_from(qa, 90)}
    questions = ["What progesterone concentration is associated with pregnancy after embryo transfer in cattle?",
                 "Does corpus luteum size affect pregnancy rate after embryo transfer?",
                 "How does embryo stage affect pregnancy after transfer of in vitro produced embryos?",
                 "What is the effect of recipient body condition score on embryo transfer success?",
                 "How do fresh and frozen embryos compare in pregnancy rate?"]
    summary = _clock(record_property, "PT-09", 30.0, [
        (f"POST /literature/query: {q[:40]}", lambda q=q: qa.http.post("/literature/query", headers=h, json={"question": q}))
        for q in questions])
    assert summary["n"] == 5


PT09_QUESTIONS = ["What progesterone concentration is associated with pregnancy after embryo transfer in cattle?",
                  "Does corpus luteum size affect pregnancy rate after embryo transfer?",
                  "How does embryo stage affect pregnancy after transfer of in vitro produced embryos?",
                  "What is the effect of recipient body condition score on embryo transfer success?",
                  "How do fresh and frozen embryos compare in pregnancy rate?"]


def test_pt09_b_the_generated_answer_is_given_within_30_seconds_on_the_demo_stack(record_property):
    """The generated answer runs only on the demonstration's stack (its language model). Run only with the owner's OK
    (5 December 2026: given, without a backup), by naming it in OVULITE_DEMO_URL. It signs in once as the demo's
    researcher (no second try: failures lock an account), asks the five questions of PT-09 one at a time, and signs out.
    It writes a sign-in, a sign-out and the passages' embeddings the app caches for each question; no record."""
    import json
    import math
    import os
    import statistics
    import time

    import httpx

    base = os.environ.get("OVULITE_DEMO_URL")
    if not base:
        pytest.skip("blocked: the QA app runs no language model, so its answers are the cited passages (timed above); the "
                    "generated answer runs only on the demo stack, and timing it there signs in, which writes to the demo's "
                    "database: it waits for the owner's OK")
    # The demo's own password, typed by the owner into the environment: never written in this file or its results.
    username, password = os.environ.get("OVULITE_DEMO_USER", "demo_research"), os.environ.get("OVULITE_DEMO_PASSWORD")
    if not password:
        pytest.skip("blocked: needs the demo account's password in OVULITE_DEMO_PASSWORD")
    with httpx.Client(base_url=base.rstrip("/"), timeout=300) as http:
        r = http.post("/auth/login", data={"username": username, "password": password})
        assert r.status_code == 200, f"sign-in refused ({r.status_code}): stopped, no second try"
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        status = _ok(http.get("/literature/status", headers=h), 200)
        answers = []
        try:
            for q in PT09_QUESTIONS:
                start = time.perf_counter()
                a = http.post("/literature/query", headers=h, json={"question": q})
                elapsed = round(time.perf_counter() - start, 3)
                body = a.json() if a.headers.get("content-type", "").startswith("application/json") else {}
                answers.append({"question": q, "status": a.status_code, "seconds": elapsed, "mode": body.get("mode"),
                                "model": body.get("model"), "fallback_reason": body.get("fallback_reason"),
                                "citations": len(body.get("citations") or []), "answer": (body.get("answer") or "")[:300]})
        finally:
            http.post("/auth/logout", headers=h)
    seconds = sorted(x["seconds"] for x in answers)
    within = sum(1 for x in answers if 200 <= x["status"] < 300 and x["seconds"] <= 30.0)
    summary = {"case": "PT-09", "how": "on the demonstration's stack", "limit_s": 30.0, "n": len(answers), "within": within,
               "median_s": round(statistics.median(seconds), 3),
               "p95_s": seconds[min(len(seconds) - 1, math.ceil(0.95 * len(seconds)) - 1)], "max_s": seconds[-1],
               "settings": status, "answers": answers}
    record_property("timings", json.dumps(summary))
    assert within >= 0.95 * len(answers), summary


def test_pt10_the_workload_runs_with_no_failure_and_no_damaged_record(qa, record_property):
    """30 staff acting every 2 to 6 seconds, 100 viewers about once a minute and the public page 60 times a minute, for
    three minutes (scripts/measure_performance.py, SRS PER-8). No request may fail or go unanswered; afterwards every
    estimate and grading answered is a stored record, one each, and the audit chain is intact."""
    import importlib.util
    import json
    import os
    from pathlib import Path

    import psycopg2

    from tests.e2e.helpers import BASE

    dsn = os.environ.get("OVULITE_QA_DSN")
    if not (dsn and dsn.rstrip("/").endswith("/ovulite_qa")):
        pytest.skip("blocked: needs OVULITE_QA_DSN naming the ovulite_qa copy, to count the records written")
    script = Path(__file__).resolve().parents[3] / "scripts" / "measure_performance.py"
    spec = importlib.util.spec_from_file_location("measure_performance", script)
    load = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(load)

    def counts():
        with psycopg2.connect(dsn) as db, db.cursor() as cur:
            cur.execute("SELECT (SELECT count(*) FROM predictions), (SELECT count(*) FROM embryo_ai_assessments), "
                        "(SELECT count(*) FROM embryo_images)")
            return cur.fetchone()

    before = counts()
    result = load.run(BASE.rstrip("/"), float(os.environ.get("OVULITE_PT_SECONDS", "180")), 30, 100, 60)
    after = counts()
    if os.environ.get("OVULITE_PT_OUT"):
        Path(os.environ["OVULITE_PT_OUT"]).write_text(json.dumps(result, indent=1), encoding="utf-8")
    requests = result["requests"]
    answered = {c: sum(1 for r in requests if r["category"] == c and 200 <= r["status"] < 300) for c in ("PER-3", "PER-4")}
    chain = _ok(qa.http.get("/audit/verify", headers=qa.admin), 200)
    failed = [r for r in requests if not 200 <= r["status"] < 300]
    summary = {"case": "PT-10", "how": "under load", "workload": result["workload"], "seconds": result["seconds"],
               "hardware": result["hardware"], "requests": len(requests), "failed": len(failed),
               "statuses": {c: v["statuses"] for c, v in result["categories"].items()}, "no_answer": result["no_answer"],
               "estimates": {"answered": answered["PER-3"], "stored": after[0] - before[0]},
               "gradings": {"answered": answered["PER-4"], "stored": after[1] - before[1], "images": after[2] - before[2]},
               "audit_chain_intact": chain["intact"]}
    record_property("timings", json.dumps(summary))
    PT_LOAD.update(result)
    assert not failed and not result["no_answer"], summary
    assert after[0] - before[0] == answered["PER-3"] and after[1] - before[1] == answered["PER-4"], summary
    assert chain["intact"] is True, chain


def _under_load(record_property, case, limit, pick):
    import json
    import math
    import statistics

    if not PT_LOAD:
        pytest.skip("blocked: the workload (PT-10) did not run")
    mine = [r for r in PT_LOAD["requests"] if pick(r)]
    assert mine, f"the workload made no request for {case}"
    seconds = sorted(r["seconds"] for r in mine)
    within = sum(1 for r in mine if 200 <= r["status"] < 300 and r["seconds"] <= limit)
    summary = {"case": case, "how": "under load", "limit_s": limit, "n": len(mine), "within": within,
               "median_s": round(statistics.median(seconds), 3),
               "p95_s": seconds[min(len(seconds) - 1, math.ceil(0.95 * len(seconds)) - 1)], "max_s": seconds[-1],
               "operations": sorted({r["operation"] for r in mine})}
    record_property("timings", json.dumps(summary))
    assert within >= 0.95 * len(mine), summary


def test_pt02_under_load_an_animal_record_opens_within_2_seconds(record_property):
    _under_load(record_property, "PT-02", 2.0, lambda r: r["category"] == "PER-1")


def test_pt04_under_load_the_dashboards_answer_within_5_seconds(record_property):
    _under_load(record_property, "PT-04", 5.0, lambda r: r["operation"].startswith("GET /dashboard/"))


def test_pt05_under_load_an_estimate_is_given_within_5_seconds(record_property):
    _under_load(record_property, "PT-05", 5.0, lambda r: r["category"] == "PER-3")


def test_pt06_under_load_an_image_is_graded_within_5_seconds(record_property):
    _under_load(record_property, "PT-06", 5.0, lambda r: r["category"] == "PER-4")


# ══════════════════════════════════════════════════════════════════════════
# Phase 5 · Machine learning evaluation (5.11). No model is trained, recalibrated or served here, and the 72 locked
# grading images are not read again: the figures are counted from the records and read from each model's own recorded
# evaluation, then compared with the chapter's. Each test keeps what it found in the JUnit report (`figures`).
# QC-01 to QC-07 run live on the QA app.

ROOT = __import__("pathlib").Path(__file__).resolve().parents[3]


def _installed(path):
    """A model's file, or a skip where it is not installed: `ml/artifacts/` and `backups/` are not in git, so CI has none."""
    if not path.exists():
        pytest.skip(f"blocked: {path.relative_to(ROOT).as_posix()} is not installed here (models are not in git)")
    return path


def _figures(record_property, found):
    import json
    record_property("figures", json.dumps(found))
    return found


def test_ml_5_11_2_the_pregnancy_dataset_is_as_the_chapter_describes(record_property):
    import pandas as pd

    d = pd.read_csv(ROOT / "OVULITE_DATASETS" / "embryo_transfers.csv", encoding="utf-8-sig", low_memory=False)
    confirmed = d[d.pregnancy_status.isin(["Pregnant", "Not Pregnant"])]
    pregnant, open_ = int((d.pregnancy_status == "Pregnant").sum()), int((d.pregnancy_status == "Not Pregnant").sum())
    dates = pd.to_datetime(d.et_date)
    rate = pregnant / len(confirmed)
    f = _figures(record_property, {
        "transfers": len(d), "confirmed": len(confirmed), "pregnant": pregnant, "not_pregnant": open_,
        "unconfirmed": len(d) - len(confirmed), "recipients_confirmed": int(confirmed.recipient_id.nunique()),
        "recipients_all": int(d.recipient_id.nunique()), "donors_all": int(d.donor_id.nunique()),
        "donors_confirmed": int(confirmed.donor_id.nunique()), "dominant_farm": d.farm_id.value_counts().index[0],
        "dominant_farm_transfers": int(d.farm_id.value_counts().iloc[0]), "first_month": dates.min().strftime("%Y-%m"),
        "last_month": dates.max().strftime("%Y-%m"), "pregnant_share": round(rate, 4), "ratio": round(open_ / pregnant, 2),
        "majority_accuracy": round(open_ / len(confirmed), 4), "prevalence_brier": round(rate * (1 - rate), 4)})
    assert (f["transfers"], f["confirmed"], f["pregnant"], f["not_pregnant"], f["unconfirmed"]) == (931, 919, 263, 656, 12)
    assert (f["recipients_confirmed"], f["donors_all"], f["dominant_farm"], f["dominant_farm_transfers"]) == (571, 91, "DZF", 767)
    assert (f["first_month"], f["last_month"], f["ratio"]) == ("2025-05", "2026-05", 2.49)
    assert round(f["majority_accuracy"], 3) == 0.714 and round(f["prevalence_brier"], 3) == 0.204


def test_ml_5_11_2_the_served_model_s_recorded_test_is_no_better_than_chance(record_property):
    """The model the QA app and every stack but the demonstration serve: its recorded held-out test (metadata.json)."""
    import json

    from app.services.model_verdict import AUC_CHANCE_CEILING

    meta = json.loads(_installed(ROOT / "ml" / "artifacts" / "v20261018_023917" / "metadata.json").read_text(encoding="utf-8"))
    best = meta["models"][meta["best_model"]]
    m = best.get("calibrated_metrics") or best["holdout_metrics"]
    f = _figures(record_property, {"version": meta["version"], "model": best["name"], "holdout": meta["split"]["holdout"]["n_samples"],
                                   "holdout_pregnant": meta["split"]["holdout"]["n_pregnant"], "roc_auc": round(m["roc_auc"], 3),
                                   "brier": round(m["brier_score"], 3), "accuracy": round(m["accuracy"], 3),
                                   "confusion": m["confusion_matrix"], "chance_ceiling": AUC_CHANCE_CEILING})
    assert f["roc_auc"] < AUC_CHANCE_CEILING
    assert f["confusion"] == {"tn": 93, "fp": 0, "fn": 72, "tp": 0}  # every case called not pregnant


def test_ml_5_11_2_the_demonstration_model_s_recorded_tests(record_property):
    """The demonstration's labelled model (DEC-157, DEC-162): its cross-validated and later-month figures, as recorded."""
    import json

    meta = json.loads(_installed(ROOT / "backups" / "demo" / "model" / "sample55-2026-12-03" / "metadata.json").read_text(encoding="utf-8"))
    cv, later = meta["all_data"]["cross_validated"]["xgboost"], meta["all_data"]["later_months_real"]["xgboost"]
    f = _figures(record_property, {"version": meta["version"], "chosen": meta["all_data"]["chosen"],
                                   "all": {k: cv["all"][k] for k in ("n", "auc", "auc_95", "accuracy", "confusion")},
                                   "real": {k: cv["real"][k] for k in ("n", "auc", "auc_95", "accuracy", "always_the_commoner_answer", "confusion")},
                                   "later_real": {k: later[k] for k in ("n", "auc", "auc_95", "accuracy", "confusion")}})
    assert f["chosen"] == "xgboost" and f["real"]["n"] == 929 and f["later_real"]["n"] == 441


def test_ml_5_11_3_the_grading_dataset_is_as_the_chapter_describes(record_property):
    import json

    import pandas as pd

    from ml.grading.morphometrics import FEATURE_NAMES

    folder = ROOT / "docs" / "dataset" / "external" / "rocha2017_bovine_blastocyst"
    labels = pd.read_csv(folder / "labels_clean.csv")
    grades = labels["Modal value"].value_counts().to_dict()
    meta = json.loads(_installed(ROOT / "ml" / "artifacts" / "grading" / "option_a_v1" / "metadata.json").read_text(encoding="utf-8"))
    images = ROOT / "docs" / "Blastocystimages" / "Blastocyst images"
    f = _figures(record_property, {
        "rows": len(labels), "labelled": int(labels["Modal value"].notna().sum()),
        "no_majority": labels.loc[labels["Modal value"].isna(), "figure_name"].tolist(),
        "grade_1": int(grades.get(1.0, 0)), "grade_2": int(grades.get(2.0, 0)), "grade_3": int(grades.get(3.0, 0)),
        "image_files": len(list(images.glob("*.jpg"))) if images.exists() else None, "features": len(FEATURE_NAMES),
        "fitted_on": meta["fitted_on"], "locked": meta["locked"]["n"], "source": meta["data"]["source"]})
    assert (f["rows"], f["labelled"], len(f["no_majority"])) == (482, 479, 3)
    assert (f["grade_1"], f["grade_2"], f["grade_3"]) == (112, 173, 194)
    assert (f["grade_1"] + f["grade_2"], f["grade_3"]) == (285, 194)
    assert (f["features"], f["fitted_on"], f["locked"]) == (36, 407, 72)
    assert f["image_files"] in (482, None)


def test_ml_5_11_3_the_grader_s_recorded_results_are_the_chapter_s(record_property):
    """Read from the grader's own record (option A, 18 November); the locked images are not read again."""
    import hashlib
    import json

    folder = ROOT / "ml" / "artifacts" / "grading" / "option_a_v1"
    meta = json.loads(_installed(folder / "metadata.json").read_text(encoding="utf-8"))
    locked = meta["locked"]
    tp, fn = locked["poor_found"], locked["poor_n"] - locked["poor_found"]
    tn, fp = locked["usable_found"], locked["usable_n"] - locked["usable_found"]
    pct = lambda x: round(100 * x, 2)  # noqa: E731
    sens, spec = tp / (tp + fn), tn / (tn + fp)
    f = _figures(record_property, {
        "chosen": meta["chosen"], "cv_accuracy": pct(meta["compared"][meta["chosen"]]["cv_mean"]),
        "correct": locked["correct"], "n": locked["n"], "accuracy": pct(locked["accuracy"]),
        "wilson_95": [pct(x) for x in locked["wilson_95"]], "always_usable": pct(locked["always_usable"]),
        "tp": tp, "fn": fn, "fp": fp, "tn": tn, "precision": pct(tp / (tp + fp)), "sensitivity": pct(sens),
        "specificity": pct(spec), "f1": pct(2 * tp / (2 * tp + fp + fn)), "balanced": round((pct(sens) + pct(spec)) / 2, 2),
        "three_grade": pct(meta["three_grade_locked"]["accuracy"]), "three_grade_correct": meta["three_grade_locked"]["correct"],
        "model_file_matches_its_record": hashlib.sha256((folder / "model.joblib").read_bytes()).hexdigest() == meta["model_sha256"]})
    assert f["chosen"].startswith("b. SVM C=1") and f["cv_accuracy"] == 77.76
    assert (f["correct"], f["n"], f["accuracy"], f["wilson_95"], f["always_usable"]) == (61, 72, 84.72, [74.68, 91.25], 59.72)
    assert (f["tp"], f["fn"], f["fp"], f["tn"]) == (23, 6, 5, 38)
    assert (f["precision"], f["sensitivity"], f["specificity"], f["f1"], f["balanced"]) == (82.14, 79.31, 88.37, 80.7, 83.84)
    assert (f["three_grade"], f["three_grade_correct"]) == (63.89, 46) and f["model_file_matches_its_record"]


def _qc_admin(qa, n):
    return {**qa.admin, "X-Forwarded-For": f"10.66.5.{n}"}


def test_qc01_a_run_over_the_programme_s_records_completes(qa, record_property):
    run = _ok(qa.http.post("/qc/run", headers=_qc_admin(qa, 1)), 200)
    s = run["summary"]
    _figures(record_property, {k: s.get(k) for k in ("status", "observations", "observations_required", "total_records",
                                                     "total_batches", "anomalous_batches", "critical_alerts", "total_alerts",
                                                     "technicians_analyzed", "protocols_analyzed")} | {"run_key": run["run_key"]})
    assert run["status"] == "complete" and run["stopped"] is False and s["total_records"] >= 931
    assert s["observations"] >= s["observations_required"] == 12


def test_qc02_injected_abnormal_batches_are_flagged(qa, record_property):
    before = _ok(qa.http.get("/qc/summary", headers=_qc_admin(qa, 2)), 200)
    run = _ok(qa.http.post("/qc/run", headers=_qc_admin(qa, 2), params={"with_synthetic": "true"}), 200)
    found = run["summary"]["synthetic_detection"]
    after = _ok(qa.http.get("/qc/summary", headers=_qc_admin(qa, 2)), 200)
    _figures(record_property, {"injected": found["batches_injected"], "detected": found["batches_detected"],
                               "kinds": [x["type"] for x in found["detected"]], "missed": found.get("missed", []),
                               "shown_figures_unchanged": before["total_records"] == after["total_records"]})
    assert found["batches_detected"] >= 1 and found["batches_detected"] == found["batches_injected"]
    assert before["total_records"] == after["total_records"]  # the injected batches never reach the real figures


def test_qc04_the_same_records_and_settings_give_the_same_findings(qa, record_property):
    from app.services.qc_alerts import fingerprint

    h = _qc_admin(qa, 4)
    first, second = _ok(qa.http.post("/qc/run", headers=h), 200), _ok(qa.http.post("/qc/run", headers=h), 200)
    alerts = lambda: sorted(fingerprint(a) for a in _ok(qa.http.get("/qc/anomalies", headers=h), 200)["alerts"] if a["still_detected"] is not False)  # noqa: E731
    a1 = alerts()
    third = _ok(qa.http.post("/qc/run", headers=h), 200)
    a2 = alerts()
    keys = ("total_records", "total_batches", "anomalous_batches", "critical_alerts", "total_alerts")
    _figures(record_property, {"run_keys": [first["run_key"], second["run_key"], third["run_key"]],
                               "new_alerts_on_repeat": [second["new_alerts"], third["new_alerts"]], "findings": len(a1),
                               "summary": {k: first["summary"][k] for k in keys}})
    assert first["run_key"] == second["run_key"] == third["run_key"]
    assert all(first["summary"][k] == second["summary"][k] == third["summary"][k] for k in keys)
    assert a1 == a2 and second["new_alerts"] == third["new_alerts"] == 0


def test_qc05_an_alert_is_critical_only_when_two_methods_agree(qa, record_property):
    from collections import Counter

    run = _ok(qa.http.post("/qc/run", headers=_qc_admin(qa, 5)), 200)
    rule = run["summary"]["settings"]["critical_from_methods"]
    alerts = _ok(qa.http.get("/qc/anomalies", headers=_qc_admin(qa, 5)), 200)["alerts"]
    _figures(record_property, {"critical_from_methods": rule, "alerts": len(alerts),
                               "by_methods": dict(Counter(f"{a['severity']}: {' + '.join(a['methods'])}" for a in alerts))})
    assert rule == 2 and alerts
    for a in alerts:
        assert a["severity"] == ("critical" if len(a["methods"]) >= rule else "warning"), a
        assert len(a["methods"]) == len(a["alert_type"].split("+"))


def test_qc06_an_alert_carries_what_supports_it(qa, record_property):
    alerts = _ok(qa.http.get("/qc/anomalies", headers=_qc_admin(qa, 6)), 200)["alerts"]
    needed = ("entity", "period", "metric_label", "metric_value", "expected_low", "expected_high", "cases", "methods",
              "description", "run_key")
    # An Isolation Forest finding weighs the month's measures together, so its own figure may sit inside its range.
    inside = [a["fingerprint"] for a in alerts if a.get("expected_low") is not None
              and a["expected_low"] <= a["metric_value"] <= a["expected_high"]]
    _figures(record_property, {"alerts": len(alerts), "fields": list(needed), "inside_their_range": len(inside),
                               "example": {k: alerts[0].get(k) for k in needed} if alerts else None})
    assert alerts
    for a in alerts:
        assert all(a.get(k) not in (None, "", []) for k in needed), a
    assert all(a["methods"] == ["Isolation Forest"] for a in alerts if a["fingerprint"] in inside)


def test_qc07_a_resolved_alert_keeps_its_history_and_is_not_raised_again(qa, record_property):
    h = _qc_admin(qa, 7)
    _ok(qa.http.post("/qc/run", headers=h), 200)
    alert = next((a for a in _ok(qa.http.get("/qc/anomalies", headers=h), 200)["alerts"] if a["status"] == "Open"), None)
    if alert is None:
        pytest.skip("blocked: the QA records hold no open alert to resolve")
    taken = _ok(qa.http.post("/qc/alerts", headers=h, json={"fingerprint": alert["fingerprint"],
                                                            "note": f"{qa.tag} QC-07: looked at the month's records"}), 201)
    done = _ok(qa.http.post(f"/qc/alerts/{taken['alert_id']}/resolve", headers=h,
                            json={"resolution": f"{qa.tag} QC-07: checked against the sheets; recorded correctly"}), 200)
    run = _ok(qa.http.post("/qc/run", headers=h), 200)
    kept = next(a for a in _ok(qa.http.get("/qc/anomalies", headers=h, params={"status": "Resolved"}), 200)["alerts"]
                if a["alert_id"] == taken["alert_id"])
    _figures(record_property, {"alert": alert["fingerprint"], "acknowledged_by": taken["acknowledged_by"],
                               "resolved_by": kept["resolved_by"], "resolution": kept["resolution"],
                               "new_alerts_after": run["new_alerts"], "status_after_run": kept["status"]})
    assert taken["status"] == "Acknowledged" and done["status"] == "Resolved"
    assert kept["status"] == "Resolved" and kept["resolved_by"] and kept["resolved_at"] and qa.tag in kept["resolution"]
    assert kept["acknowledged_by"] and qa.tag in (kept["acknowledgement_note"] or "")
    assert run["new_alerts"] == 0  # the resolved finding is not raised again as new


# ══════════════════════════════════════════════════════════════════════════
# Phase 8 · Defects found while testing, fixed and retested. DEF-08 and DEF-09 came from the owner's look at the
# administrator's dashboard on 5 December: the filters moved the charts but not the programme's counts or the
# pregnancy rate, and the funnel said cleaved embryos were "104.7% of" the mature oocytes.

def _window(**extra):
    return {"date_from": "2025-01-01", "date_to": TODAY.isoformat(), **extra}


def test_def08_every_panel_of_the_dashboard_follows_its_filters_and_they_agree(qa, record_property):
    h = {**qa.admin, "X-Forwarded-For": "10.66.8.1"}
    options = _ok(qa.http.get("/dashboard/filters", headers=h), 200)["farm_locations"]
    farms = ["DZF"] if "DZF" in options else options
    found = {}
    for label, params in (("all", _window()), ("farm", _window(farm_location=farms[0]))):
        kpis = _ok(qa.http.get("/dashboard/kpis", headers=h, params=params), 200)
        funnel = {s["name"]: s for s in _ok(qa.http.get("/dashboard/funnel", headers=h, params=params), 200)["stages"]}
        charts = _ok(qa.http.get("/dashboard/charts", headers=h, params=params), 200)["kpis"]
        s, k = kpis["scope"], {x["key"]: x for x in kpis["kpis"]}
        found[label] = s
        # The counts add up, and every panel reads the same records: the trends' cards, the pregnancy rate, the funnel
        # and the charts.
        assert s["pregnant"] + s["not_pregnant"] == s["with_result"] and s["with_result"] + s["no_result"] == s["transfers"]
        assert s["transfers"] == k["transfers_completed"]["value"] == funnel["Transfers"]["value"] == charts["total_transfers"]
        assert s["with_result"] == k["pregnancy_rate"]["n"] and s["pregnant"] == funnel["Pregnancies"]["value"]
        assert k["pregnancy_rate"]["value"] == round(100 * s["pregnant"] / s["with_result"], 1)
        assert (s["pregnant"], s["with_result"]) == (charts["pregnant"], charts["with_outcome"])
    listed = _ok(qa.http.get("/transfers/", headers=h, params={"farm": farms[0], "date_from": "2025-01-01",
                                                               "date_to": TODAY.isoformat(), "page_size": 1}), 200)["total"]
    _figures(record_property, {"farm": farms[0], **{f"{label}_{key}": v for label, s in found.items() for key, v in s.items()},
                               "farm_transfers_listed": listed})
    assert found["farm"]["transfers"] == listed < found["all"]["transfers"]
    for key in ("donors", "recipients", "opu_sessions", "ivf_batches", "embryos", "pregnant"):
        assert found["farm"][key] <= found["all"][key], key
    # An embryo is at its OPU session's farm: with no session at the farm in the window, no embryo is counted there.
    if found["farm"]["opu_sessions"] == 0:
        assert found["farm"]["embryos"] == 0 and found["farm"]["ivf_batches"] == 0


def test_def09_the_funnel_compares_ivf_counts_over_the_batches_that_record_both(qa, record_property):
    h = {**qa.embryologist, "X-Forwarded-For": "10.66.8.2"}
    farm = f"{qa.tag} funnel farm"
    donor = _ok(qa.http.post("/donors/", headers=qa.admin, json={"tag_id": f"{qa.tag}-F"}), 201)["donor_id"]
    sire = _ok(qa.http.post("/sires/", headers=qa.admin, json={"name": f"{qa.tag}-FS"}), 201)["sire_id"]
    opu = _ok(qa.http.post("/opu-sessions/", headers={**qa.admin, "X-Forwarded-For": "10.66.8.2"},  # DEC-178
                           json={"donor_id": donor, "opu_date": TODAY.isoformat(), "oocytes_recovered": 40,
                                 "farm_location": farm}), 201)["opu_id"]
    ivm = _ok(qa.http.post(f"/lab/opu-sessions/{opu}/ivm-batches", headers=h,
                           json={"ivm_date": TODAY.isoformat(), "oocytes_in": 40, "mature_oocytes_out": 30}), 200, 201)["ivm_batch_id"]
    # One batch records every count; the other its cleaved embryos and blastocysts but not its mature oocytes.
    _ok(qa.http.post("/ivf-batches/", headers=h, json={"opu_id": opu, "ivm_batch_id": ivm, "ivf_date": TODAY.isoformat(),
                                                       "sire_id": sire, "oocytes_used": 10, "mature_oocytes": 10,
                                                       "cleaved_embryos": 8, "blastocysts": 4}), 201)
    _ok(qa.http.post("/ivf-batches/", headers=h, json={"opu_id": opu, "ivm_batch_id": ivm, "ivf_date": TODAY.isoformat(),
                                                       "sire_id": sire, "oocytes_used": 20, "cleaved_embryos": 20,
                                                       "blastocysts": 6}), 201)
    params = {"date_from": TODAY.isoformat(), "date_to": TODAY.isoformat(), "farm_location": farm}
    stages = {s["name"]: s for s in _ok(qa.http.get("/dashboard/funnel", headers=qa.admin, params=params), 200)["stages"]}
    kpis = {k["key"]: k for k in _ok(qa.http.get("/dashboard/kpis", headers=qa.admin, params=params), 200)["kpis"]}
    cleaved, blasts = stages["Cleaved Embryos"], stages["Blastocysts"]
    _figures(record_property, {"mature": stages["Mature Oocytes"]["value"], "cleaved": cleaved["value"], "blastocysts": blasts["value"],
                               "cleaved_share": cleaved["conversion_pct_from_previous"], "cleaved_note": cleaved["cohort_note"],
                               "blastocyst_share": blasts["conversion_pct_from_previous"],
                               "cleavage_rate": kpis["cleavage_rate"]["value"], "blastocyst_rate": kpis["blastocyst_rate"]["value"]})
    # Summed over both batches cleaved would read 28 of 10 mature (280%); over the batch that records both it is 8 of 10.
    assert (stages["Mature Oocytes"]["value"], cleaved["value"]) == (10, 28)
    assert cleaved["conversion_pct_from_previous"] == 80.0 == kpis["cleavage_rate"]["value"]
    assert (cleaved["paired_value"], cleaved["paired_previous"]) == (8, 10) and "1 of 2 IVF batches" in cleaved["cohort_note"]
    assert blasts["conversion_pct_from_previous"] == round(100 * 10 / 28, 1) == kpis["blastocyst_rate"]["value"]
