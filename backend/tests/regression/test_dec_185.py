"""Regression: the bell and the worklist read the orders' steps once until a record changes (12 December 2026; DEC-185,
P1 phase 5 item 10).

``order_handoffs.steps()`` reads every order of the organization; the bell asks for it on every screen. It is kept per
organization and worked out again when a record it reads changes (the audit trail's highest id), when the day turns, and
at least every ``_CACHE_SECONDS``.
"""
from datetime import date, timedelta

from app.services import order_handoffs

from .test_dec_182 import _embryo
from .test_order_progress import _client, _order

TODAY = date.today()


def _counting(monkeypatch):
    calls = []
    real = order_handoffs._steps

    def counted(*args):
        calls.append(args[2])
        return real(*args)

    monkeypatch.setattr(order_handoffs, "_steps", counted)
    return calls


def _transfer_step(rows, line_id):
    return next((r for r in rows if r["key"] == f"transfer:{line_id}"), None)


def test_the_steps_are_kept_until_a_record_changes_or_the_day_turns(client, auth_headers, db_session, admin_org_id,
                                                                    monkeypatch):
    calls = _counting(monkeypatch)
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, purpose="Embryo transfer")
    line = order["lines"][0]["line_id"]

    first = order_handoffs.steps(db_session, admin_org_id, TODAY)
    assert _transfer_step(first, line) is None
    again = order_handoffs.steps(db_session, admin_org_id, TODAY)
    assert again == first and len(calls) == 1  # nothing changed: kept

    # A record the steps read changes: worked out again, and the new step is there.
    embryo = _embryo(db_session, admin_org_id, line)
    step = _transfer_step(order_handoffs.steps(db_session, admin_org_id, TODAY), line)
    assert len(calls) == 2 and step["count"] == 1 and embryo.code in step["detail"]  # named by its code (DEC-188)
    _embryo(db_session, admin_org_id, line)
    assert _transfer_step(order_handoffs.steps(db_session, admin_org_id, TODAY), line)["count"] == 2
    assert len(calls) == 3

    # The day turns: a step may fall due or overdue, so the steps are worked out again.
    order_handoffs.steps(db_session, admin_org_id, TODAY + timedelta(days=1))
    assert len(calls) == 4

    # What a caller is given is its own: changing it changes nothing kept.
    rows = order_handoffs.steps(db_session, admin_org_id, TODAY + timedelta(days=1))
    rows[0]["title"] = "changed by a caller"
    assert order_handoffs.steps(db_session, admin_org_id, TODAY + timedelta(days=1))[0]["title"] != "changed by a caller"
    assert len(calls) == 4


def test_the_steps_are_kept_at_most_their_time(client, auth_headers, db_session, admin_org_id, monkeypatch):
    calls = _counting(monkeypatch)
    order_handoffs.steps(db_session, admin_org_id, TODAY)
    key, _, rows = order_handoffs._cache[admin_org_id]
    order_handoffs._cache[admin_org_id] = (key, -order_handoffs._CACHE_SECONDS - 1.0, rows)  # kept too long ago
    order_handoffs.steps(db_session, admin_org_id, TODAY)
    assert len(calls) == 2


def test_the_bell_and_the_worklist_show_a_new_step_at_once(client, auth_headers, db_session, admin_org_id):
    farm = _client(db_session, admin_org_id)
    order = _order(client, auth_headers, farm.client_id, purpose="Embryo transfer")
    line = order["lines"][0]["line_id"]

    def keys(path):
        answer = client.get(path, headers=auth_headers)
        assert answer.status_code == 200, answer.text
        return {r["key"] for r in answer.json()["order_steps"]}

    assert f"transfer:{line}" not in keys("/vet/worklist")
    _embryo(db_session, admin_org_id, line)
    assert f"transfer:{line}" in keys("/vet/worklist")
