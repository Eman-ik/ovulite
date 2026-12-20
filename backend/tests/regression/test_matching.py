"""Regression: embryo-recipient matching (SRS Module 11, UC-12; migration 056, DEC-152).

The installed pregnancy model does no better than chance, so ranking is not offered and the answer says why; the ranking itself is
tested with a stand-in model whose recorded test beats chance.
"""
import datetime as dt

import pytest

from app.models import AuditEvent, ETTransfer, MatchRecommendation, PlannedTransfer, RecipientEvaluation
from app.services import matching

from .two_organizations import add_user, headers, login

TODAY = dt.date.today()
DAY = str(TODAY + dt.timedelta(days=1))


class Model:
    """Estimates from the CL size alone, so the order is known; `auc` is what its recorded test says."""
    model_name, version, model_sha256 = "stand-in", "v1", "a" * 64

    def __init__(self, auc=0.72, odd=()):
        self.metadata = {"best_model": "m", "models": {"m": {"holdout_metrics": {"roc_auc": auc}}}, "split": {"holdout": {"n_samples": 200}}}
        self.odd = odd

    def predict(self, features, explain=True):
        p = round(float(features["cl_measure_mm"]) / 50, 4)
        odd = [f"CL size {features['cl_measure_mm']} is unusual"] if features["cl_measure_mm"] in self.odd else []
        return {"probability": p, "probability_percent": round(p * 100, 1), "risk_band": "Moderate", "uncertainty_level": "Not quantified", "uncertainty_note": "Not quantified.",
                "is_ood": bool(odd), "ood_reasons": odd, "shap_values": {"contributions": [{"feature": "cl_measure_mm", "value": 0.1, "case_value": str(features["cl_measure_mm"])}]}}


@pytest.fixture
def vet(client, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "match_vet", "veterinarian")
    return headers(login(client, "match_vet"))


@pytest.fixture
def herd(client, auth_headers, vet, db_session, admin_org_id):
    """An embryo and five recipients: CL 25, 20 and 15 (eligible), one Not Recommended, one with no CL."""
    embryo = client.post("/embryos/", headers=auth_headers, json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Transferable", "fresh_or_frozen": "Fresh"}).json()["embryo_id"]
    protocol = client.post("/protocols/", headers=auth_headers, json={"name": "MATCH-P"}).json()["protocol_id"]
    ids = {}
    for tag, cl, extra in (("M-25", 25, {}), ("M-20", 20, {"farm_location": "North Farm", "breed": "Sahiwal"}), ("M-15", 15, {}), ("M-NR", 30, {}), ("M-0", 0, {})):
        ids[tag] = client.post("/recipients/", headers=vet, json={"tag_id": tag, **extra}).json()["recipient_id"]
        body = {"evaluation_date": str(TODAY), "cl_diameter_mm": cl, "cl_side": "Left", "body_condition_score": 3, "cl_present": cl > 0,
                "eligibility": "Not Recommended" if tag == "M-NR" else "Acceptable"}
        assert client.post(f"/vet/recipients/{ids[tag]}/evaluations", headers=vet, json=body).status_code == 201
        assert client.post("/vet/enrollments", headers=vet, json={"recipient_id": ids[tag], "protocol_id": protocol, "start_date": str(TODAY - dt.timedelta(days=9))}).status_code == 201
    return {"embryo": embryo, **ids}


def ask(client, vet, herd, **more):
    return client.post("/matching/recommendations", headers=vet, json={"embryo_id": herd["embryo"], "planned_for": DAY, **more})


def test_fr11_12_ranking_is_refused_and_says_why_while_the_model_is_at_chance(client, vet, herd, monkeypatch, db_session):
    monkeypatch.setattr(matching, "serving_model", lambda: Model(auc=0.49))
    said = client.get("/matching/status", headers=vet).json()
    assert said["available"] is False and "did not clearly beat chance" in said["reason"] and "0.49" in said["reason"]
    refused = ask(client, vet, herd)
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "matching_unavailable"
    monkeypatch.setattr(matching, "serving_model", lambda: None)
    assert "No pregnancy model is installed" in client.get("/matching/status", headers=vet).json()["reason"]
    assert ask(client, vet, herd).status_code == 409 and db_session.query(MatchRecommendation).count() == 0


def test_fr11_8_the_eligible_recipients_are_listed_without_a_model_and_the_others_say_why(client, vet, herd, monkeypatch):
    monkeypatch.setattr(matching, "serving_model", lambda: None)
    found = client.get("/matching/candidates", headers=vet, params={"embryo_id": herd["embryo"], "on_date": DAY}).json()
    assert [r["tag"] for r in found["eligible"]] == ["M-15", "M-20", "M-25"]  # by tag: no order of merit
    assert not any("probability" in str(r) or "estimate" in r for r in found["eligible"])
    why = {r["tag"]: r["reason"] for r in found["left_out"]}
    assert "Not Recommended" in why["M-NR"] and "no CL" in why["M-0"]
    row = found["eligible"][0]
    assert (row["evaluation"]["cl_mm"], row["evaluation"]["current"], row["protocol"], row["history"]["transfers"]) == (15.0, True, "MATCH-P", 0)
    by = lambda **f: [r["tag"] for r in client.get("/matching/candidates", headers=vet, params={"embryo_id": herd["embryo"], "on_date": DAY, **f}).json()["eligible"]]  # noqa: E731
    assert by(farm="North Farm") == ["M-20"] and by(breed="Sahiwal") == ["M-20"] and by(bcs_min=3.5) == [] and by(bcs_min=3, bcs_max=3) == ["M-15", "M-20", "M-25"]


def test_fr4_15_a_recipient_who_may_be_pregnant_or_is_planned_is_left_out(client, vet, herd, db_session):
    client.post("/transfers/", headers=vet, json={"et_number": 880_001, "et_date": str(TODAY - dt.timedelta(days=40)), "recipient_id": herd["M-25"], "pc1_date": str(TODAY - dt.timedelta(days=5)), "pc1_result": "Pregnant"})
    other = client.post("/embryos/", headers=vet, json={}).status_code
    assert other in (403, 422)  # the lab's
    db_session.add(PlannedTransfer(organization_id=db_session.query(ETTransfer).first().organization_id, recipient_id=herd["M-20"], embryo_id=herd["embryo"], planned_date=TODAY, status="Planned"))
    db_session.flush()
    taken = client.get("/matching/candidates", headers=vet, params={"embryo_id": herd["embryo"], "on_date": DAY})
    assert taken.status_code == 409 and "reserved" in taken.text  # the embryo is hers already
    db_session.query(PlannedTransfer).update({"embryo_id": herd["embryo"] + 0})
    pool = matching.pool(db_session, db_session.query(ETTransfer).first().organization_id, TODAY + dt.timedelta(days=1))
    why = {r["tag"]: r["reason"] for r in pool["left_out"]}
    assert "recorded pregnant" in why["M-25"] and "already planned" in why["M-20"] and [r["tag"] for r in pool["eligible"]] == ["M-15"]


def test_fr11_4_to_11_9_the_shortlist_keeps_estimate_evidence_and_uncertainty_apart(client, vet, herd, monkeypatch, db_session):
    monkeypatch.setattr(matching, "serving_model", lambda: Model(odd=(25.0,)))
    made = ask(client, vet, herd, estrus_date=str(TODAY - dt.timedelta(days=6)), shortlist=2)
    assert made.status_code == 201, made.text
    got = made.json()
    assert [(r["rank"], r["tag"], r["estimate"]["percent"]) for r in got["ranked"]] == [(1, "M-25", 50.0), (2, "M-20", 40.0)] and got["pool_size"] == 3
    first = got["ranked"][0]
    assert first["evidence"]["evaluation"]["cl_mm"] == 25.0 and first["uncertainty"]["level"] == "Not quantified" and first["reasons"][0]["input"] == "CL size"
    assert "technician" in first["missing"] and first["inputs"]["heat_day"] == 7
    assert first["out_of_distribution"] and any("unlike the cases" in x for x in got["limitations"])  # FR11.9, FR11.7
    assert got["status"] == "Suggested" and "Nothing was planned or recorded" in got["next_step"]
    assert db_session.query(AuditEvent).filter_by(target_type="match_recommendation", target_id=str(got["recommendation_id"])).count() == 1  # FR11.6
    assert db_session.query(MatchRecommendation).one().model_sha256 == "a" * 64


def test_fr5_22_a_recipient_with_too_little_recorded_is_not_estimated_and_named(client, vet, herd, monkeypatch, db_session):
    monkeypatch.setattr(matching, "serving_model", lambda: Model())
    db_session.query(RecipientEvaluation).filter(RecipientEvaluation.recipient_id == herd["M-25"]).update({"evaluation_date": TODAY - dt.timedelta(days=60)})
    db_session.flush()
    got = ask(client, vet, herd).json()  # an evaluation two months old is not this cycle's
    assert [r["tag"] for r in got["ranked"]] == ["M-20", "M-15"]
    assert [r["reason"] for r in got["left_out"] if r["tag"] == "M-25"] == ["Not estimated: CL size not recorded for this cycle"]
    assert any("1 eligible recipient could not be estimated" in x for x in got["limitations"])


def test_fr11_8_at_least_one_candidate(client, vet, herd, monkeypatch):
    monkeypatch.setattr(matching, "serving_model", lambda: Model())
    refused = ask(client, vet, herd, farm="Nowhere")
    assert refused.status_code == 422 and "Choose at least one candidate" in refused.text
    only = ask(client, vet, herd, recipient_ids=[herd["M-15"]], estrus_date=str(TODAY - dt.timedelta(days=6))).json()
    assert [r["tag"] for r in only["ranked"]] == ["M-15"]


def test_fr11_5_11_10_11_11_a_choice_is_kept_with_its_reason_and_records_no_transfer(client, vet, herd, monkeypatch, db_session):
    monkeypatch.setattr(matching, "serving_model", lambda: Model())
    when = {"estrus_date": str(TODAY - dt.timedelta(days=6))}
    choose = lambda rec, **body: client.post(f"/matching/recommendations/{rec}/choice", headers=vet, json=body)  # noqa: E731
    first = ask(client, vet, herd, **when).json()["recommendation_id"]
    approved = choose(first, recipient_id=herd["M-25"]).json()
    assert (approved["status"], approved["chosen_tag"], approved["chosen_rank"], approved["decided_by"]) == ("Approved", "M-25", 1, "match_vet")
    assert choose(first, recipient_id=herd["M-20"], reason="changed").status_code == 409  # a decision is not changed

    second = ask(client, vet, herd, **when).json()["recommendation_id"]
    assert choose(second, recipient_id=herd["M-15"]).status_code == 422  # another than the first needs its reason
    other = choose(second, recipient_id=herd["M-15"], reason="Nearest to the lab").json()
    assert (other["status"], other["chosen_rank"], other["choice_reason"]) == ("Overridden", 3, "Nearest to the lab")

    third = ask(client, vet, herd, **when).json()["recommendation_id"]
    assert choose(third, recipient_id=None).status_code == 422
    assert choose(third, recipient_id=None, reason="None is ready").json()["status"] == "Declined"

    assert db_session.query(ETTransfer).count() == 0 and db_session.query(PlannedTransfer).count() == 0  # FR11.10, BR11.5
    listed = client.get("/matching/recommendations", headers=vet).json()
    assert [r["status"] for r in listed] == ["Declined", "Overridden", "Approved"]
    assert db_session.query(AuditEvent).filter_by(target_type="match_recommendation").count() == 6  # three made, three decided


def test_a_recipient_no_longer_available_is_not_approved(client, vet, herd, monkeypatch):
    monkeypatch.setattr(matching, "serving_model", lambda: Model())
    made = ask(client, vet, herd, estrus_date=str(TODAY - dt.timedelta(days=6))).json()["recommendation_id"]
    client.post("/transfers/", headers=vet, json={"et_number": 880_002, "et_date": str(TODAY), "recipient_id": herd["M-25"]})
    refused = client.post(f"/matching/recommendations/{made}/choice", headers=vet, json={"recipient_id": herd["M-25"]})
    assert refused.status_code == 409 and "awaiting a pregnancy check" in refused.text


def test_an_embryo_that_cannot_be_used_is_not_matched(client, auth_headers, vet, herd):
    spent = client.post("/embryos/", headers=auth_headers, json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "In Culture"}).json()["embryo_id"]
    assert client.get("/matching/candidates", headers=vet, params={"embryo_id": spent, "on_date": DAY}).status_code == 409
    assert client.get("/matching/candidates", headers=vet, params={"embryo_id": 999_999, "on_date": DAY}).status_code == 404
    assert [e["embryo_id"] for e in client.get("/matching/embryos", headers=vet).json()] == [herd["embryo"]]
