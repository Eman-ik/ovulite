"""Regression: artificial insemination recorded and checked (SRS FR4.30–FR4.35, FR7.29; PLAN 5.4, DEC-106).

The insemination tables (migration 024) held only imported history: nothing could record a cycle or its check, a cow
inseminated last week could receive an embryo, and no insemination rate existed. Now a cycle is recorded with its
decision, an insemination is checked by the transfer rules, the worklist shows checks due and overdue, a cow that may
be pregnant by either route is held, and the rate stands apart from every ET figure.
"""
from datetime import date, timedelta

from app.models import ETTransfer, Recipient
from app.models.insemination import InseminationCheck, InseminationCycle

from .two_organizations import add_user, headers, login

TODAY = date.today()


def _cow(db_session, org_id, tag):
    cow = Recipient(organization_id=org_id, tag_id=tag)
    db_session.add(cow)
    db_session.flush()
    return cow


def _inseminate(client, h, cow_id, on, expected=201, **fields):
    body = {"recipient_id": cow_id, "decision": "Inseminated", "insemination_date": on.isoformat(),
            "insemination_time": "09:30", "semen_type": "Sexed", "straw_batch": "B-12", **fields}
    response = client.post("/inseminations/", headers=h, json=body)
    assert response.status_code == expected, response.text
    return response.json()


def test_fr4_30_a_cycle_is_recorded_with_its_decision_and_an_insemination_is_checked(client, auth_headers, db_session,
                                                                                     admin_org_id):
    cow = _cow(db_session, admin_org_id, "AI-COW-1")
    add_user(db_session, admin_org_id, "ai_lab", "embryologist")
    lab = headers(login(client, "ai_lab"))
    assert client.post("/inseminations/", headers=lab, json={"recipient_id": cow.recipient_id,
                                                             "decision": "Protocol stopped"}).status_code == 403
    for refused in ({"decision": "Inseminated"},
                    {"decision": "Not inseminated"},
                    {"decision": "Protocol stopped", "insemination_date": TODAY.isoformat()},
                    {"decision": "Inseminated", "insemination_date": (TODAY + timedelta(days=1)).isoformat()}):
        assert client.post("/inseminations/", headers=auth_headers,
                           json={"recipient_id": cow.recipient_id, **refused}).status_code == 422, refused
    skipped = client.post("/inseminations/", headers=auth_headers, json={
        "recipient_id": cow.recipient_id, "decision": "Not inseminated", "decision_reason": "Follicle 8 mm, too small",
        "follicle_check_date": (TODAY - timedelta(days=12)).isoformat(), "follicle_side": "Left",
        "follicle_size_mm": 8, "treatments": [{"treatment_date": (TODAY - timedelta(days=20)).isoformat(),
                                               "treatment": "GnRH"}]})
    assert skipped.status_code == 201 and skipped.json()["status"] == "Not inseminated", skipped.text
    assert [t["treatment"] for t in skipped.json()["treatments"]] == ["GnRH"]

    done = _inseminate(client, auth_headers, cow.recipient_id, TODAY - timedelta(days=50))
    assert (done["status"], done["due"], done["overdue"], done["animal_tag"]) == ("Awaiting check", True, True, "AI-COW-1")
    worklist = client.get("/inseminations/", headers=auth_headers, params={"view": "overdue"}).json()
    assert [c["cycle_id"] for c in worklist["items"]] == [done["cycle_id"]]

    url = f"/inseminations/{done['cycle_id']}/checks"
    assert client.post(url, headers=auth_headers, json={"check_date": (TODAY - timedelta(days=51)).isoformat(),
                                                        "result": "Open"}).status_code == 422
    assert client.post(url, headers=auth_headers, json={"check_date": TODAY.isoformat(),
                                                        "result": "Lost"}).status_code == 422
    checked = client.post(url, headers=auth_headers, json={"check_date": TODAY.isoformat(), "result": "Open"})
    assert checked.status_code == 201 and checked.json()["status"] == "Open", checked.text
    assert client.post(url, headers=auth_headers, json={"check_date": TODAY.isoformat(),
                                                        "result": "Pregnant"}).status_code == 409
    assert client.post(f"/inseminations/{skipped.json()['cycle_id']}/checks", headers=auth_headers,
                       json={"check_date": TODAY.isoformat(), "result": "Open"}).status_code == 409
    assert client.get("/inseminations/", headers=auth_headers, params={"view": "awaiting"}).json()["items"] == []


def test_fr4_35_a_cow_that_may_be_pregnant_is_held_whichever_way(client, auth_headers, db_session, admin_org_id):
    cow = _cow(db_session, admin_org_id, "AI-COW-2")
    transfer_cow = _cow(db_session, admin_org_id, "AI-COW-3")
    # A cow awaiting a check after a transfer is not inseminated.
    db_session.add(ETTransfer(organization_id=admin_org_id, et_number=77001, et_date=TODAY - timedelta(days=10),
                              recipient_id=transfer_cow.recipient_id))
    db_session.flush()
    refused = _inseminate(client, auth_headers, transfer_cow.recipient_id, TODAY, expected=409)
    assert "ET 77001" in refused["detail"]

    # A cow inseminated ten days ago, with no Open result since, takes no embryo and starts no protocol.
    done = _inseminate(client, auth_headers, cow.recipient_id, TODAY - timedelta(days=10))
    blocked = client.post("/transfers/", headers=auth_headers, json={
        "et_number": 77002, "et_date": TODAY.isoformat(), "recipient_id": cow.recipient_id})
    assert blocked.status_code == 409 and "inseminated" in blocked.text, blocked.text
    assert _inseminate(client, auth_headers, cow.recipient_id, TODAY, expected=409)
    # An Open result releases her.
    client.post(f"/inseminations/{done['cycle_id']}/checks", headers=auth_headers,
                json={"check_date": TODAY.isoformat(), "result": "Open"})
    assert client.post("/transfers/", headers=auth_headers, json={
        "et_number": 77002, "et_date": TODAY.isoformat(), "recipient_id": cow.recipient_id}).status_code == 201

    # An imported cycle names the cow by tag only; it holds her all the same.
    tagged = _cow(db_session, admin_org_id, "AI-COW-4")
    db_session.add(InseminationCycle(organization_id=admin_org_id, animal_tag="AI-COW-4", decision="Inseminated",
                                     insemination_date=TODAY - timedelta(days=5)))
    db_session.flush()
    assert client.post("/transfers/", headers=auth_headers, json={
        "et_number": 77003, "et_date": TODAY.isoformat(), "recipient_id": tagged.recipient_id}).status_code == 409


def test_fr4_15_a_recipient_lost_to_follow_up_is_held_no_longer(client, auth_headers, db_session, admin_org_id):
    cow = _cow(db_session, admin_org_id, "AI-COW-5")
    db_session.add(ETTransfer(organization_id=admin_org_id, et_number=77010, et_date=TODAY - timedelta(days=40),
                              recipient_id=cow.recipient_id, follow_up_lost_on=TODAY - timedelta(days=2),
                              follow_up_lost_reason="Moved"))
    db_session.flush()
    assert client.post("/transfers/", headers=auth_headers, json={
        "et_number": 77011, "et_date": TODAY.isoformat(), "recipient_id": cow.recipient_id}).status_code == 201


def test_fr7_29_the_insemination_rate_stands_apart_and_says_when_there_are_too_few(client, auth_headers, db_session,
                                                                                   admin_org_id):
    def cycles(n, result):
        for i in range(n):
            cycle = InseminationCycle(organization_id=admin_org_id, animal_tag=f"R-{result}-{i}", decision="Inseminated",
                                      insemination_date=TODAY - timedelta(days=60))
            db_session.add(cycle)
            db_session.flush()
            if result:
                db_session.add(InseminationCheck(organization_id=admin_org_id, cycle_id=cycle.cycle_id,
                                                 check_date=TODAY - timedelta(days=25), result=result))
        db_session.flush()

    cycles(6, "Pregnant")
    cycles(4, "Open")
    cycles(3, None)
    few = client.get("/inseminations/rate", headers=auth_headers).json()
    assert (few["with_result"], few["pregnant"], few["awaiting"], few["rate_pct"]) == (10, 6, 3, None)
    assert "too few to state a rate" in few["statement"]
    cycles(6, "Pregnant")
    cycles(4, "Open")
    rate = client.get("/inseminations/rate", headers=auth_headers).json()
    assert (rate["with_result"], rate["pregnant"], rate["rate_pct"]) == (20, 12, 60.0)
    # Never an ET figure: the dashboard's pregnancy rate has no result from these.
    kpis = client.get("/dashboard/kpis", headers=auth_headers).json()["kpis"]
    assert next(k for k in kpis if k["key"] == "pregnancy_rate")["n"] == 0
