"""The owner's feedback of 25 November (DEC-146): messages reach the administrator, the model's test leaves the dashboards, a
stage nobody recorded is not 0, the researcher reads analyses and no name, and results are entered on one page."""
from datetime import date, timedelta

import pytest

from app.models.consultation import ConsultationRequest
from app.models.donor import Donor
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.prediction import Prediction
from app.models.pregnancy_check import PregnancyCheck
from app.models.record_correction import RecordCorrection
from app.models.recipient import Recipient
from app.models.technician import Technician

from ..et_numbers import next_et_number
from .two_organizations import add_organization, add_user, headers, login

TODAY = date.today()


def ago(days):
    return TODAY - timedelta(days=days)


def _as(client, db, org, role):
    add_user(db, org, f"of_{role}", role)
    return headers(login(client, f"of_{role}"))


def _transfer(db, org, **fields):
    t = ETTransfer(organization_id=org, et_number=next_et_number(), et_date=fields.pop("et_date", ago(120)), **fields)
    db.add(t)
    db.flush()
    return t


# ── messages and the bell ──

def test_a_visitors_lead_is_on_the_administrators_home_and_bell_and_nobody_elses(client, auth_headers, db_session, admin_org_id):
    """Since DEC-171 only leads from the public page are taken: a viewer's consultation request is not counted."""
    add_user(db_session, admin_org_id, "of_asker", "viewer")
    viewer = headers(login(client, "of_asker"))
    assert client.post("/consultations/", headers=viewer, json={"message": "Not counted"}).status_code == 201
    sent = client.post("/public/inquiries", json={"name": "Of Asker", "email": "asker@example.org", "phone": "0300-1234567",
                                                  "message": "How do I start?", "farm": "Asker Farm"})
    assert sent.status_code == 201, sent.text
    assert db_session.query(ConsultationRequest).filter_by(message="Not counted").count() == 1
    home = {i["key"]: i for i in client.get("/dashboard/home", headers=auth_headers).json()["items"]}
    assert home["messages_waiting"]["value"] == 1 and home["messages_waiting"]["link"] == "/messages"
    bell = {a["metric_key"]: a for a in client.get("/dashboard/alerts", headers=auth_headers).json()["alerts"]}
    assert bell["messages_waiting"]["link"] == "/messages" and bell["messages_waiting"]["title"].startswith("1 message")
    for role in ("embryologist", "veterinarian", "researcher"):
        theirs = {a["metric_key"] for a in client.get("/dashboard/alerts", headers=_as(client, db_session, admin_org_id, role)).json()["alerts"]}
        assert not theirs & {"messages_waiting", "signups_waiting", "accounts_locked"}, role


def test_the_quality_alerts_are_in_the_administrators_bell_and_each_alert_names_its_page(client, auth_headers, db_session, admin_org_id, monkeypatch):
    """DEC-149: an alert can be answered from where it is seen. Every alert a role may see names a page that role opens."""
    from app.api.dashboard import _ALERT_PAGES, DASHBOARD_SCOPE
    from app.services import role_home
    monkeypatch.setattr(role_home, "quality_open", lambda db, user: {"value": 3})
    bell = {a["metric_key"]: a for a in client.get("/dashboard/alerts", headers=auth_headers).json()["alerts"]}
    assert bell["qc_alerts_open"]["link"] == "/quality" and bell["qc_alerts_open"]["title"] == "3 quality alerts to answer"
    for role in ("embryologist", "veterinarian", "researcher"):
        theirs = client.get("/dashboard/alerts", headers=_as(client, db_session, admin_org_id, role)).json()["alerts"]
        assert "qc_alerts_open" not in {a["metric_key"] for a in theirs}, role
    for role, scope in DASHBOARD_SCOPE.items():
        for key in scope["alerts"] or ():
            assert _ALERT_PAGES[key].get(role), (role, key)
    assert all("admin" in pages for pages in _ALERT_PAGES.values())
    assert not any(page.startswith(("/transfers", "/quality", "/activity")) for pages in _ALERT_PAGES.values()
                   for role, page in pages.items() if role == "researcher")


# ── dashboards ──

def test_no_dashboard_shows_the_models_test(client, auth_headers, db_session, admin_org_id):
    for who in (auth_headers, _as(client, db_session, admin_org_id, "researcher")):
        assert "model_auc" not in {k["key"] for k in client.get("/dashboard/kpis", headers=who).json()["kpis"]}


def test_a_lab_stage_no_batch_records_is_left_out_with_the_reason_not_shown_as_0(client, auth_headers, db_session, admin_org_id):
    donor = Donor(organization_id=admin_org_id, tag_id="OF-D")
    db_session.add(donor)
    db_session.flush()
    opu = OPUSession(organization_id=admin_org_id, donor_id=donor.donor_id, opu_date=ago(20), oocytes_recovered=20)
    db_session.add(opu)
    db_session.flush()
    db_session.add(IVFBatch(organization_id=admin_org_id, opu_id=opu.opu_id, ivf_date=ago(19), oocytes_used=20, cleaved_embryos=12, blastocysts=5))
    db_session.flush()
    answer = client.get("/dashboard/funnel", headers=auth_headers, params={"date_from": str(ago(40)), "date_to": str(TODAY)}).json()
    stages = {s["name"]: s for s in answer["stages"]}
    assert "Mature Oocytes" not in stages and stages["Cleaved Embryos"]["value"] == 12
    assert stages["Cleaved Embryos"]["conversion_pct_from_previous"] is None
    assert "not recorded" in stages["Cleaved Embryos"]["cohort_note"]
    left = {o["name"]: o["reason"] for o in answer["omitted_stages"]}
    assert "none of the 1 IVF batches" in left["Mature Oocytes"]


# ── the researcher ──

def test_the_researcher_sees_names_on_screen_and_codes_in_files(client, auth_headers, db_session, admin_org_id):
    """DEC-193 (19 December 2026): the researcher reads people and farms by name on the analysis screens; the files she
    exports stay coded, and filtering by a staff member stays the administrators' (FR7.27)."""
    tech = Technician(organization_id=admin_org_id, name="Feedback Person", role="ET Technician")
    db_session.add(tech)
    db_session.flush()
    for i in range(24):
        _transfer(db_session, admin_org_id, technician_id=tech.technician_id, farm_location="Feedback Farm",
                  pc1_result="Pregnant" if i % 3 == 0 else "Open")
    research = _as(client, db_session, admin_org_id, "researcher")
    for path in ("/research/technicians", "/analytics/explore"):
        theirs = client.get(path, headers=research)
        assert theirs.status_code == 200, (path, theirs.text[:200])
        assert "Feedback Person" in theirs.text, path
    assert "Feedback Farm" in client.get("/analytics/explore", headers=research).text
    for path in ("/research/technician-protocol", "/research/trends", "/research/completeness", "/research/attribution",
                 "/analytics/groups", "/analytics/laboratory"):
        assert client.get(path, headers=research).status_code == 200, path
    coded = client.get("/reports/export/coded-transfers", headers=research)
    assert coded.status_code == 200 and "Feedback Person" not in coded.text and "Feedback Farm" not in coded.text
    options = client.get("/dashboard/filters", headers=research).json()
    assert options["technicians"] == [] and "Feedback Farm" in options["farm_locations"]
    assert client.get("/dashboard/kpis", headers=research, params={"farm_location": "Feedback Farm"}).status_code == 200
    assert client.get("/analytics/explore", headers=research, params={"farm_location": "Feedback Farm"}).status_code == 200
    assert client.get("/analytics/groups", headers=research, params={"farm": "Feedback Farm"}).status_code == 200
    for path in ("/dashboard/kpis", "/analytics/explore"):
        assert client.get(path, headers=research, params={"technician_id": tech.technician_id}).status_code == 403, path
    assert client.get("/reports/export/analytics", headers=research, params={"farm": "Feedback Farm"}).status_code == 403
    assert client.get("/reports/export/coded-transfers", headers=research, params={"farm": "x"}).status_code == 422


def test_the_explore_counts_agree_with_the_records(client, auth_headers, db_session, admin_org_id):
    """GET /analytics/explore counts first checks as outcome_counts does, and names no technician under 20 results."""
    small = Technician(organization_id=admin_org_id, name="Few Results Person", role="ET Technician")
    db_session.add(small)
    db_session.flush()
    for result in ("Pregnant", "Open", "Open", None):
        _transfer(db_session, admin_org_id, technician_id=small.technician_id, pc1_result=result,
                  pc2_result="Pregnant" if result == "Pregnant" else None, et_date=ago(90))
    answer = client.get("/analytics/explore", headers=auth_headers).json()
    total = answer["total"]
    assert (total["N"], total["k"], total["n"], total["wait"], total["k2"], total["n2"]) == (4, 1, 3, 1, 1, 1)
    assert sum(d["N"] for d in answer["days"]) == 4
    names = {g["key"] for g in answer["groups"]["technician"]}
    assert "Few Results Person" not in names and "Technicians with fewer than 20 results" in names
    assert "Few Results Person" not in str(answer["pairs"])
    assert {"opu_sessions", "bl", "by_month", "filters_applied"} <= set(answer["laboratory"])


def test_the_researchers_files_are_the_coded_transfers_and_the_rates_only(client, db_session, admin_org_id):
    research = _as(client, db_session, admin_org_id, "researcher")
    keys = {d["key"] for d in client.get("/reports/datasets", headers=research).json()["datasets"]}
    assert keys == {"analytics", "coded-transfers"}
    for dataset in ("transfers", "embryos", "bank", "opu-sessions", "ivf-batches", "predictions", "grading", "inseminations", "qc-audit"):
        assert client.get(f"/reports/export/{dataset}", headers=research).status_code == 403, dataset


def test_the_researchers_home_links_open_for_them(client, db_session, admin_org_id):
    items = client.get("/dashboard/home", headers=_as(client, db_session, admin_org_id, "researcher")).json()["items"]
    assert items and all(i["link"].startswith("/analytics/") for i in items)


def test_the_analysis_pages_counts_agree_with_the_records(client, auth_headers, db_session, admin_org_id):
    for result in ("Pregnant", "Open", "Open", None):
        _transfer(db_session, admin_org_id, pc1_result=result, pc2_result="Pregnant" if result == "Pregnant" else None, et_date=ago(90))
    answer = client.get("/analytics/groups", headers=auth_headers).json()
    month = next(g for g in answer["by_month"] if g["key"] == ago(90).strftime("%Y-%m"))
    assert month["results"]["Pregnant"] >= 1 and month["results"]["Open"] >= 2 and month["results"][""] >= 1
    for part in ("by_month", "by_protocol", "by_grade", "by_sire", "by_fresh_or_frozen"):
        assert sum(sum(g["results"].values()) for g in answer[part]) == answer["transfers"], part
    assert {"first": "Pregnant", "second": "Pregnant", "transfers": 1} in answer["second_checks"]


# ── entering results ──

@pytest.fixture
def vet(client, db_session, admin_org_id):
    return _as(client, db_session, admin_org_id, "veterinarian")


def _save(client, who, *changes, reason="Checked against the farm's register"):
    return client.post("/vet/results", headers=who, json={"reason": reason, "changes": list(changes)})


def _corrections(db, t):
    return {(c.record_type, c.field, c.old_value, c.new_value) for c in db.query(RecordCorrection).filter_by(transfer_id=t.transfer_id)}


def test_every_transfer_is_listed_with_both_checks_as_recorded(client, vet, db_session, admin_org_id):
    cow = Recipient(organization_id=admin_org_id, tag_id="OF-COW")
    db_session.add(cow)
    db_session.flush()
    t = _transfer(db_session, admin_org_id, recipient_id=cow.recipient_id, pc1_result="Open", pc1_date=ago(90))
    other = add_organization(db_session, "of-other")
    _transfer(db_session, other.organization_id, pc1_result="Pregnant")
    rows = client.get("/vet/results", headers=vet).json()
    row = next(r for r in rows if r["transfer_id"] == t.transfer_id)
    assert (row["recipient_tag"], row["pc1_result"], row["pc1_date"], row["pc2_result"], row["corrected"]) == \
        ("OF-COW", "Open", str(ago(90)), None, False)
    assert len(rows) == db_session.query(ETTransfer).filter_by(organization_id=admin_org_id).count()


def test_a_change_without_a_check_row_corrects_the_register_and_reaches_the_prediction(client, vet, db_session, admin_org_id):
    t = _transfer(db_session, admin_org_id, pc1_result="Open", pc1_date=ago(90))
    made = Prediction(organization_id=admin_org_id, transfer_id=t.transfer_id, model_name="m", model_version="v", probability=0.3,
                      actual_outcome="Open")
    db_session.add(made)
    db_session.flush()
    answer = _save(client, vet, {"transfer_id": t.transfer_id, "version": t.version, "pc1_result": "Pregnant", "pc2_result": "Pregnant",
                                 "pc2_date": str(ago(60))})
    assert answer.json() == {"saved": [t.transfer_id], "refused": []}, answer.text
    db_session.refresh(t)
    db_session.refresh(made)
    assert (t.pc1_result, t.pc1_date, t.pc2_result, t.pc2_date) == ("Pregnant", ago(90), "Pregnant", ago(60))
    assert made.actual_outcome == "Pregnant"
    assert ("transfer", "pc1_result", "Open", "Pregnant") in _corrections(db_session, t) or \
        any(c[1:] == ("pc1_result", "Open", "Pregnant") for c in _corrections(db_session, t))
    row = next(r for r in client.get("/vet/results", headers=vet).json() if r["transfer_id"] == t.transfer_id)
    assert row["corrected"] is True and row["pc2_result"] == "Pregnant"


def test_a_change_with_entered_checks_corrects_the_check_and_the_register_together(client, vet, db_session, admin_org_id):
    t = _transfer(db_session, admin_org_id, pc1_result="Open", pc1_date=ago(90))
    check = PregnancyCheck(organization_id=admin_org_id, transfer_id=t.transfer_id, check_date=ago(90), result="Open", days_post_transfer=30)
    db_session.add(check)
    db_session.flush()
    answer = _save(client, vet, {"transfer_id": t.transfer_id, "pc1_result": "Pregnant", "pc2_result": "Open", "pc2_date": str(ago(60))})
    assert answer.json()["saved"] == [t.transfer_id], answer.text
    db_session.refresh(t)
    db_session.refresh(check)
    assert check.result == "Pregnant" and t.pc1_result == "Pregnant" and t.pc2_result == "Open"
    rows = db_session.query(PregnancyCheck).filter_by(transfer_id=t.transfer_id).order_by(PregnancyCheck.check_date).all()
    assert [(r.result, r.check_date, r.days_post_transfer) for r in rows][1] == ("Open", ago(60), 60)
    fields = {c[1] for c in _corrections(db_session, t)}
    assert {"result", "pc1_result"} <= fields
    # and again, on the second check that is now an entered one
    again = _save(client, vet, {"transfer_id": t.transfer_id, "pc2_result": "Pregnant"})
    assert again.json()["saved"] == [t.transfer_id], again.text
    db_session.refresh(t)
    assert t.pc2_result == "Pregnant" and db_session.query(PregnancyCheck).filter_by(transfer_id=t.transfer_id).count() == 2


def test_one_refused_row_says_why_and_the_others_are_saved(client, vet, db_session, admin_org_id):
    good = _transfer(db_session, admin_org_id, pc1_result="Open", pc1_date=ago(90))
    empty = _transfer(db_session, admin_org_id)
    lost = _transfer(db_session, admin_org_id, follow_up_lost_on=ago(30), follow_up_lost_reason="Sold")
    sexed = _transfer(db_session, admin_org_id, pc1_result="Pregnant", fetal_sexing="Female")
    stale = _transfer(db_session, admin_org_id, pc1_result="Open")
    other = add_organization(db_session, "of-refuse")
    theirs = _transfer(db_session, other.organization_id, pc1_result="Open")
    changes = [
        {"transfer_id": good.transfer_id, "pc1_result": "Recheck"},
        {"transfer_id": empty.transfer_id, "pc2_result": "Pregnant"},
        {"transfer_id": lost.transfer_id, "pc1_result": "Open"},
        {"transfer_id": sexed.transfer_id, "pc1_result": "Open"},
        {"transfer_id": stale.transfer_id, "pc1_result": "Pregnant", "version": stale.version + 3},
        {"transfer_id": theirs.transfer_id, "pc1_result": "Pregnant"},
    ]
    answer = _save(client, vet, *changes).json()
    assert answer["saved"] == [good.transfer_id]
    why = {r["transfer_id"]: r["message"] for r in answer["refused"]}
    assert "first check before the second" in why[empty.transfer_id] and "lost to follow-up" in why[lost.transfer_id]
    assert "fetal sex" in why[sexed.transfer_id] and "Changed by" in why[stale.transfer_id] and "not found" in why[theirs.transfer_id]
    for t in (empty, lost, sexed, stale, theirs):
        db_session.refresh(t)
    assert empty.pc2_result is None and sexed.pc1_result == "Pregnant" and stale.pc1_result == "Open" and theirs.pc1_result == "Open"


@pytest.mark.parametrize("change,message", [
    ({"pc1_date": str(date(2001, 1, 1))}, "before its transfer"),
    ({"pc2_result": "Pregnant"}, "not pregnant at the first check"),
    ({"pc2_result": "Open", "pc2_date": str(ago(100))}, "must be after the first"),
    ({}, "Nothing is changed"),
])
def test_what_cannot_be_is_refused(client, vet, db_session, admin_org_id, change, message):
    t = _transfer(db_session, admin_org_id, pc1_result="Open", pc1_date=ago(90))
    answer = _save(client, vet, {"transfer_id": t.transfer_id, **change}).json()
    assert not answer["saved"] and message in answer["refused"][0]["message"], answer


def test_results_need_a_reason_a_real_date_and_the_right_role(client, vet, auth_headers, db_session, admin_org_id):
    t = _transfer(db_session, admin_org_id, pc1_result="Open")
    change = {"transfer_id": t.transfer_id, "pc1_result": "Pregnant"}
    # A recorded result changed without a reason is refused, saying so; a first result needs none (DEC-181).
    unreasoned = _save(client, vet, change, reason="").json()
    assert not unreasoned["saved"] and "Give the reason" in unreasoned["refused"][0]["message"], unreasoned
    first = _transfer(db_session, admin_org_id)
    assert _save(client, vet, {"transfer_id": first.transfer_id, "pc1_result": "Pregnant", "pc1_date": str(TODAY)},
                 reason=None).json()["saved"] == [first.transfer_id]
    assert _save(client, vet, {**change, "pc1_date": str(TODAY + timedelta(days=2))}).status_code == 422
    assert _save(client, vet, {**change, "pc1_result": "Perhaps"}).status_code == 422
    assert _save(client, vet, change, change).status_code == 422  # listed twice
    for role in ("embryologist", "researcher", "viewer"):
        who = _as(client, db_session, admin_org_id, role)
        assert client.get("/vet/results", headers=who).status_code == 403 and _save(client, who, change).status_code == 403, role
    assert _save(client, auth_headers, change).json()["saved"] == [t.transfer_id]  # the administrator may too
