"""Two presses of Save at the same moment save one record, on PostgreSQL (SRS REL-9; Phase 2 step 31).

Six requests with the same Idempotency-Key are sent at once from separate threads to the running backend: they race on
the unique (user, key) row, one runs, the others wait for it and get its answer. Exactly one embryo is recorded.
"""
import threading
import uuid

import httpx
import pytest

from tests.e2e.helpers import BASE

pytestmark = pytest.mark.e2e


def test_rel_9_presses_at_the_same_moment_save_one_record(client, headers):
    lab = headers["embryologist"]
    note = f"REL-9 live check {uuid.uuid4().hex[:10]}"
    body = {"stage": 7, "grade": 2, "status": "In Culture", "fresh_or_frozen": "Fresh", "notes": note, "origin": "Brought in"}
    key = f"live-{uuid.uuid4().hex}"
    answers, start = [], threading.Barrier(6)
    total = lambda: client.get("/embryos/", headers=lab, params={"page_size": 1}).json()["total"]  # noqa: E731
    before = total()

    def press():
        with httpx.Client(base_url=BASE, timeout=60) as http:
            start.wait()
            answers.append(http.post("/embryos/", headers={**lab, "Idempotency-Key": key}, json=body))

    threads = [threading.Thread(target=press) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert [a.status_code for a in answers] == [201] * 6, [a.text[:120] for a in answers]
    assert len({a.json()["embryo_id"] for a in answers}) == 1
    assert sum(a.headers.get("Idempotent-Replayed") == "true" for a in answers) == 5
    assert total() == before + 1
    again = client.post("/embryos/", headers={**lab, "Idempotency-Key": f"live-{uuid.uuid4().hex}"}, json=body)
    assert again.status_code == 201 and again.json()["embryo_id"] != answers[0].json()["embryo_id"]  # a new press
