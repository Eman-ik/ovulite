"""Regression: the embryo bank's storage places (owner, 11 December 2026; DEC-179).

A tank has a name, a canister is a letter, a cane (or goblet) and a straw's position are whole numbers from 1. A cane's
positions are added as the next numbers after its last, as many as asked (1 to 50), all or none; a position is never
typed out of order. The answers name the field that is wrong.
"""
from ..et_numbers import next_et_number


def _refused_field(answer, field):
    assert answer.status_code == 422, answer.text
    return [e for e in answer.json()["detail"] if e["loc"][-1] == field]


def test_wrong_names_are_refused_with_their_field(client, auth_headers):
    tank = f"Tank {next_et_number() % 90 + 5}-{next_et_number()}"
    base = {"tank": tank, "canister": "A", "cane": "1", "position": "1"}
    for field, value in (("canister", "47"), ("cane", "-20"), ("position", "0"), ("position", "x"), ("tank", "--"),
                         ("cane", "100")):
        answer = client.post("/storage-locations/", headers=auth_headers, json={**base, field: value})
        assert _refused_field(answer, field), (field, value, answer.text)
    # A lower-case letter is the same canister.
    made = client.post("/storage-locations/", headers=auth_headers, json={**base, "canister": "a"})
    assert made.status_code == 201, made.text
    assert made.json()["canister"] == "A"


def test_a_position_is_the_next_number_never_a_gap(client, auth_headers):
    tank = f"GAP-{next_et_number()}"
    first = {"tank": tank, "canister": "B", "cane": "2"}
    gap = client.post("/storage-locations/", headers=auth_headers, json={**first, "position": "70"})
    assert gap.status_code == 422 and "next straw position" in gap.json()["detail"] and "is 1" in gap.json()["detail"]
    assert client.post("/storage-locations/", headers=auth_headers, json={**first, "position": "1"}).status_code == 201
    assert client.post("/storage-locations/", headers=auth_headers, json={**first, "position": "1"}).status_code == 409


def test_a_canes_positions_are_added_in_one_go(client, auth_headers):
    tank = f"BATCH-{next_et_number()}"
    cane = {"tank": tank, "canister": "C", "cane": "3"}
    made = client.post("/storage-locations/batch", headers=auth_headers, json={**cane, "count": 4})
    assert made.status_code == 201, made.text
    assert [p["position"] for p in made.json()] == ["1", "2", "3", "4"]
    more = client.post("/storage-locations/batch", headers=auth_headers, json={**cane, "count": 2})
    assert [p["position"] for p in more.json()] == ["5", "6"]
    assert client.post("/storage-locations/batch", headers=auth_headers, json={**cane, "count": 51}).status_code == 422
    assert client.post("/storage-locations/batch", headers=auth_headers, json={**cane, "count": 0}).status_code == 422
    too_many = client.post("/storage-locations/batch", headers=auth_headers, json={**cane, "count": 50})
    assert too_many.status_code == 201  # 7 to 56
    over = client.post("/storage-locations/batch", headers=auth_headers, json={**cane, "count": 50})
    assert over.status_code == 422 and "99" in over.json()["detail"]
    listed = [p for p in client.get("/storage-locations/", headers=auth_headers).json() if p["tank"] == tank]
    assert len(listed) == 56 and all(p["embryo_id"] is None for p in listed)
