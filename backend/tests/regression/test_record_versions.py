"""Regression: a save made from an older version is refused (SRS REL-8, AT-38; migration 028, PLAN step 3.2, DEC-100).

When two people edited the same record, the later save replaced the earlier one without a word. Every record people
edit now carries a version; a save that sends the version it read is refused (409) when the record has changed since,
with who changed it and when. Two saves at the same moment are refused by the database itself.
"""
import pytest
from sqlalchemy import text

from tests.et_numbers import next_et_number

from .test_corrections import (WHY, _calving, _check, _embryo, _enrollment, _evaluation, _ivf, _ivm, _observation, _opu,
                               _recipient, _transfer, _treatment)
from .two_organizations import add_user, headers, login


def _stale(response) -> dict:
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "changed_since_read", detail
    return detail


def test_at_38_the_second_of_two_saves_is_refused_with_who_changed_it_and_when(client, auth_headers, db_session,
                                                                                admin_org_id):
    add_user(db_session, admin_org_id, "ver_vet", "veterinarian")
    vet = headers(login(client, "ver_vet"))
    t = _transfer(client, auth_headers, cl_measure_mm=10)
    path = f"/transfers/{t['transfer_id']}"
    read = client.get(path, headers=auth_headers).json()["version"]  # the administrator opens the record
    first = client.put(path, headers=vet, json={"cl_measure_mm": 12}, params={"version": read})
    assert first.status_code == 200 and first.json()["version"] == read + 1, first.text
    detail = _stale(client.put(path, headers=auth_headers, json={"cl_measure_mm": 14}, params={"version": read}))
    assert detail["changed_by"] == "ver_vet" and detail["changed_at"] and detail["version"] == read + 1
    assert "ver_vet" in detail["message"]
    assert float(client.get(path, headers=auth_headers).json()["cl_measure_mm"]) == 12  # the first save stands
    again = client.put(path, headers=auth_headers, json={"cl_measure_mm": 14}, params={"version": read + 1})
    assert again.status_code == 200 and again.json()["version"] == read + 2, again.text


def _transfer_edit(client, h):
    t = _transfer(client, h)
    return "PUT", f"/transfers/{t['transfer_id']}", {"cl_measure_mm": 11}, t["transfer_id"]


def _simple(path, create, change, key):
    def make(client, h):
        created = client.post(path, headers=h, json=create())
        assert created.status_code == 201, created.text
        return "PUT", f"{path}{created.json()[key]}", change, created.json()[key]
    return make


def _protocol_step(client, h):
    protocol = client.post("/protocols/", headers=h, json={"name": f"VER-P-{next_et_number()}"}).json()["protocol_id"]
    step = client.post(f"/vet/protocols/{protocol}/steps", headers=h, json={"day_offset": 0, "step_name": "GnRH"})
    assert step.status_code == 201, step.text
    return "PATCH", f"/vet/protocol-steps/{step.json()['step_id']}", {"step_name": "GnRH, 100 ug"}, step.json()["step_id"]


MAKERS = [
    _transfer_edit, _check, _calving, _embryo, _observation, _opu, _ivf, _ivm, _treatment, _enrollment, _evaluation,
    _protocol_step,
    _simple("/donors/", lambda: {"tag_id": f"VER-D-{next_et_number()}"}, {"breed": "Holstein"}, "donor_id"),
    _simple("/sires/", lambda: {"name": f"VER-S-{next_et_number()}"}, {"breed": "Angus"}, "sire_id"),
    _simple("/recipients/", lambda: {"tag_id": f"VER-R-{next_et_number()}"}, {"farm_location": "Block B"},
            "recipient_id"),
    _simple("/protocols/", lambda: {"name": f"VER-P-{next_et_number()}"}, {"description": "seven days"}, "protocol_id"),
    _simple("/technicians/", lambda: {"name": f"VER-T-{next_et_number()}"}, {"role": "Veterinarian"}, "technician_id"),
    _simple("/laboratories/", lambda: {"name": f"VER-L-{next_et_number()}"}, {"city": "Lahore"}, "laboratory_id"),
    _simple("/clients/", lambda: {"name": f"VER-C-{next_et_number()}"}, {"notes": "pays on delivery"}, "client_id"),
]


@pytest.mark.parametrize("make", MAKERS, ids=[getattr(m, "__name__", "simple") for m in MAKERS])
def test_every_record_people_edit_refuses_a_save_from_an_older_version(client, auth_headers, make):
    method, path, body, _ = make(client, auth_headers)
    first = client.request(method, path, headers=auth_headers, json=body, params={"version": 1, **WHY})
    assert first.status_code == 200, first.text
    assert first.json()["version"] == 2
    detail = _stale(client.request(method, path, headers=auth_headers, json=body, params={"version": 1, **WHY}))
    assert detail["version"] == 2 and detail["changed_by"] == "admin"


def test_a_save_that_sends_no_version_is_not_checked(client, auth_headers):
    """Scripts and older clients keep working; the screens send the version (frontend/src)."""
    t = _transfer(client, auth_headers)
    path = f"/transfers/{t['transfer_id']}"
    for value in (11, 12):
        assert client.put(path, headers=auth_headers, json={"cl_measure_mm": value}).status_code == 200


# The refused write rolls back the test's own transaction, as it rolls back a real request's; the harness then warns
# that its transaction is already gone. Nothing is left over for the next test.
@pytest.mark.filterwarnings("ignore:transaction already deassociated from connection")
def test_two_saves_at_the_same_moment_are_refused_by_the_database(client, auth_headers, monkeypatch):
    """Another save lands after this one read the record and before it writes: the database update matches no row,
    and the answer is 409, not a server error."""
    import app.api.transfers as transfers

    t = _transfer(client, auth_headers)
    real = transfers.note_corrections

    def another_save_lands_first(db, record, *args, **kwargs):
        db.execute(text("UPDATE et_transfers SET version = version + 1 WHERE transfer_id = :id"),
                   {"id": record.transfer_id})
        return real(db, record, *args, **kwargs)

    monkeypatch.setattr(transfers, "note_corrections", another_save_lands_first)
    detail = _stale(client.put(f"/transfers/{t['transfer_id']}", headers=auth_headers, json={"cl_measure_mm": 13}))
    assert "changed by someone else" in detail["message"]


def test_a_save_refused_as_stale_asks_for_no_reason_first(client, auth_headers):
    """The version is checked before anything else, so a stale form is told so, not asked why it corrects a value."""
    t = _transfer(client, auth_headers, pc1_result="Pregnant", pc1_date="2026-01-30", et_date="2026-01-01",
                  recipient_id=_recipient(client, auth_headers))
    path = f"/transfers/{t['transfer_id']}"
    assert client.put(path, headers=auth_headers, json={"cl_measure_mm": 9}, params={"version": 1}).status_code == 200
    _stale(client.put(path, headers=auth_headers, json={"pc1_result": "Open"}, params={"version": 1}))
