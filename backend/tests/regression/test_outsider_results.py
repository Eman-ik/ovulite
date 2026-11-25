"""Regression: the public and viewer results (SRS FR7.30–FR7.33, SEC-17, SEC-12; demo critical path item 3, DEC-107).

Outsiders had no results at all. Now anyone sees the programme's totals without signing in, an approved viewer sees
more, and nothing but totals ever leaves: no record and no name; a group with fewer than 20 checked transfers is
hidden, with whatever would let it be worked out by subtraction.
"""
import json
from collections import defaultdict
from datetime import date

from app.middleware import rate_limiter
from app.models import ETTransfer, Recipient, ReviewFlag
from app.models.embryo import Embryo
from app.services.outsider_results import hide_small

from .two_organizations import add_user, headers, login

SECRETS = ("SECRET-TAG-77", "Secret Valley Farm")


def _transfers(db_session, org_id, n, *, result, breed="Local crossbred", fresh="Fresh", on=date(2025, 11, 10),
               pc2=None, lost=False):
    for i in range(n):
        cow = Recipient(organization_id=org_id, tag_id=f"{SECRETS[0]}-{breed[:4]}-{fresh[:2]}-{str(result)[:2]}-{on}-{i}-{str(pc2)[:2]}",
                        breed=breed)
        embryo = Embryo(organization_id=org_id, fresh_or_frozen=fresh, stage=7, grade=1)
        db_session.add_all([cow, embryo])
        db_session.flush()
        db_session.add(ETTransfer(organization_id=org_id, et_date=on, recipient_id=cow.recipient_id,
                                  embryo_id=embryo.embryo_id, farm_location=SECRETS[1], pc1_result=result,
                                  pc2_result=pc2, follow_up_lost_on=on if lost else None,
                                  follow_up_lost_reason="Sold" if lost else None))
    db_session.flush()


def test_fr7_30_anyone_sees_the_programme_totals_and_nothing_else(client, db_session, admin_org_id):
    _transfers(db_session, admin_org_id, 15, result="Pregnant")
    _transfers(db_session, admin_org_id, 25, result="Open")
    _transfers(db_session, admin_org_id, 3, result="Recheck")
    _transfers(db_session, admin_org_id, 2, result=None, lost=True)
    response = client.get("/public/results")  # no sign-in
    assert response.status_code == 200, response.text
    body = response.json()
    first = body["first_check"]
    assert (first["transfers"], first["with_result"], first["pregnant"], first["awaiting"],
            first["lost_to_follow_up"], first["rate_pct"]) == (45, 40, 15, 3, 2, 37.5)
    assert body["farms_served"] == 1 and body["as_of"] and body["data_through"] == "2025-11-10"
    assert body["definitions"]["first_check_rate"] and body["min_group"] == 20
    assert any(m["month"] == "2025-11" and m["first_check"]["rate_pct"] == 37.5 for m in body["monthly"])
    text = json.dumps(body)
    for secret in SECRETS:  # no animal, farm or other identity reaches an outsider (FR7.32)
        assert secret.lower() not in text.lower()
    assert client.get("/public/results", params={"months": 1}).status_code == 422


def test_fr7_32_small_groups_are_hidden_with_whatever_would_reveal_them():
    def group(name, n):
        return {"group": name, "first_check": {"with_result": n, "pregnant": n // 2, "rate_pct": 50.0, "hidden": False}}
    shown = hide_small([group("a", 6), group("b", 40), group("c", 100)])
    assert [g["first_check"]["hidden"] for g in shown] == [True, True, False]  # 6 alone could be subtracted out
    assert shown[0]["first_check"]["pregnant"] is None and shown[1]["first_check"]["rate_pct"] is None
    enough = hide_small([group("a", 12), group("b", 9), group("c", 100)])
    assert [g["first_check"]["hidden"] for g in enough] == [True, True, False]  # 21 hidden together: none extra
    assert [g["first_check"]["hidden"] for g in hide_small([group("a", 25), group("b", 30)])] == [False, False]


def test_fr7_31_a_viewer_sees_more_by_period_breed_and_fresh_or_frozen(client, auth_headers, db_session, admin_org_id):
    _transfers(db_session, admin_org_id, 18, result="Pregnant", pc2="Pregnant")
    _transfers(db_session, admin_org_id, 4, result="Pregnant", pc2="Open")
    _transfers(db_session, admin_org_id, 20, result="Open", fresh="Frozen", on=date(2025, 12, 5))
    _transfers(db_session, admin_org_id, 5, result="Open", breed="Holstein Friesian")
    add_user(db_session, admin_org_id, "results_viewer", "viewer")
    add_user(db_session, admin_org_id, "results_vet", "veterinarian")
    viewer, vet = headers(login(client, "results_viewer")), headers(login(client, "results_vet"))
    assert client.get("/viewer/results").status_code == 401
    assert client.get("/viewer/results", headers=vet).status_code == 403  # a staff role is not an outsider page user
    one = db_session.query(ETTransfer).filter(ETTransfer.pc2_result == "Open").first()
    db_session.add(ReviewFlag(organization_id=admin_org_id, record_type="transfer", transfer_id=one.transfer_id,
                              kind="pc1_pregnant_pc2_open", source_key="k-1"))
    db_session.flush()

    body = client.get("/viewer/results", headers=viewer).json()
    assert body["retained"] == {"pairs": 22, "still_pregnant": 18, "rate_pct": 81.8, "hidden": False,
                                "not_pregnant_under_review": 1}
    # Two breeds: Holstein has 5 results, so it is hidden, and Local crossbred with it, or the total less Local
    # crossbred would give Holstein away (FR7.32).
    breeds = {g["group"]: g["first_check"] for g in body["by_breed"]}
    assert breeds["Holstein Friesian"]["hidden"] and breeds["Holstein Friesian"]["pregnant"] is None
    assert breeds["Local crossbred"]["hidden"] and breeds["Local crossbred"]["rate_pct"] is None
    assert breeds["Local crossbred"]["with_result"] == 42 and body["first_check"]["with_result"] == 47
    assert set(body["breeds"]) == {"Local crossbred", "Holstein Friesian"}
    frozen = client.get("/viewer/results", headers=viewer, params={"fresh_or_frozen": "Frozen"}).json()
    assert (frozen["first_check"]["with_result"], frozen["first_check"]["rate_pct"]) == (20, 0.0)
    november = client.get("/viewer/results", headers=viewer, params={"from_month": "2025-11", "to_month": "2025-11"})
    assert november.json()["first_check"]["with_result"] == 27 and november.json()["period"]["to_month"] == "2025-11"
    holstein = client.get("/viewer/results", headers=viewer, params={"breed": "Holstein Friesian"}).json()
    assert holstein["first_check"]["hidden"] and holstein["first_check"]["rate_pct"] is None  # 5 results: hidden
    assert client.get("/viewer/results", headers=viewer, params={"from_month": "2025-13"}).status_code == 422
    assert client.get("/viewer/results", headers=auth_headers).status_code == 200  # an administrator previews it
    for secret in SECRETS:
        assert secret.lower() not in json.dumps(body).lower()


def test_sec12_the_public_page_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(rate_limiter, "RATE_LIMIT_PER_MINUTE", 3)
    monkeypatch.setattr(rate_limiter, "_BUCKETS", defaultdict(rate_limiter.deque))
    statuses = [client.get("/public/results").status_code for _ in range(4)]
    assert statuses == [200, 200, 200, 429]
