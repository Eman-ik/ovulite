"""Regression: a record could be linked to another organization's donor, OPU session, IVF batch or transfer.

Only the transfer endpoints checked their foreign keys. OPU sessions, IVF batches, embryos and protocol logs stored
whatever ids they were sent, so organization B could hang its records off organization A's and then read A's donor
tag back through its own lab inventory. Every write path now refuses a reference to another organization's row, and
refuses a reference to a missing row with the same message.
"""
import pytest

from app.models import Embryo, OPUSession
from app.services.tenancy import CrossOrganizationReference

from .two_organizations import DAY, add_organization, add_user, headers, login, seed_records
from tests.et_numbers import next_et_number

D = DAY.isoformat()


@pytest.fixture
def orgs(client, auth_headers, admin_org_id, db_session):
    other = add_organization(db_session, "references-other-org")
    add_user(db_session, other.organization_id, "refs_other_admin", "admin")
    return {
        "a": seed_records(db_session, admin_org_id, "A"),
        "b": seed_records(db_session, other.organization_id, "B"),
        "b_id": other.organization_id,
        "b_headers": headers(login(client, "refs_other_admin")),
    }


# (method, path, body built from organization B's own ids, field to point at organization A, kind of record).
# Bodies meet the other rules too: an IVF batch names its IVM batch (BR3.5), a transfer its recipient (BR4.3).
WRITES = [
    ("POST", "/opu-sessions/?confirm_mismatch=true", lambda b: {"opu_date": D, "donor_id": b["donor"]}, "donor_id", "donor"),
    ("POST", "/opu-sessions/?confirm_mismatch=true", lambda b: {"opu_date": D, "donor_id": b["donor"]}, "technician_id", "technician"),
    ("POST", "/opu-sessions/?confirm_mismatch=true", lambda b: {"opu_date": D, "donor_id": b["donor"]}, "laboratory_id", "laboratory"),
    ("POST", "/ivf-batches/", lambda b: {"opu_id": b["opu"], "ivm_batch_id": b["ivm"]}, "opu_id", "opu"),
    ("POST", "/ivf-batches/", lambda b: {"opu_id": b["opu"], "ivm_batch_id": b["ivm"]}, "sire_id", "sire"),
    ("POST", "/ivf-batches/", lambda b: {"opu_id": b["opu"], "ivm_batch_id": b["ivm"]}, "embryologist_id", "technician"),
    ("POST", "/ivf-batches/", lambda b: {"opu_id": b["opu"], "ivm_batch_id": b["ivm"]}, "ivm_batch_id", "ivm"),
    ("POST", "/embryos/", lambda b: {"origin": "Brought in", }, "donor_id", "donor"),
    ("POST", "/embryos/", lambda b: {"origin": "Brought in", }, "sire_id", "sire"),
    ("POST", "/embryos/", lambda b: {"origin": "Brought in", }, "opu_id", "opu"),
    ("POST", "/embryos/", lambda b: {}, "ivf_batch_id", "ivf"),
    ("POST", "/protocol-logs/", lambda b: {}, "transfer_id", "transfer"),
    ("POST", "/protocol-logs/", lambda b: {}, "protocol_id", "protocol"),
    ("POST", "/protocol-logs/", lambda b: {}, "enrollment_id", "enrollment"),
    ("POST", "/protocol-logs/", lambda b: {}, "step_id", "step"),
    ("POST", "/transfers/", lambda b: {"et_date": D, "recipient_id": b["unenrolled_recipient"], "et_number": next_et_number()}, "laboratory_id", "laboratory"),
    ("POST", "/transfers/", lambda b: {"et_date": D, "recipient_id": b["unenrolled_recipient"], "et_number": next_et_number()}, "embryo_id", "free_embryo"),
    ("POST", "/recipients/", lambda b: {"tag_id": "REC-NEW"}, "laboratory_id", "laboratory"),
    ("POST", "/vet/enrollments", lambda b: {"recipient_id": b["unenrolled_recipient"], "protocol_id": b["protocol"],
                                            "start_date": D}, "technician_id", "technician"),
    ("POST", "/vet/transfers/{transfer}/pregnancy-checks?confirm_early_check=true", lambda b: {"check_date": D, "result": "Pregnant"},
     "technician_id", "technician"),
    ("POST", "/vet/recipients/{recipient}/evaluations", lambda b: {"evaluation_date": D}, "technician_id", "technician"),
    ("POST", "/vet/recipients/{recipient}/evaluations", lambda b: {"evaluation_date": D}, "transfer_id", "transfer"),
    ("POST", "/lab/opu-sessions/{opu}/ivm-batches", lambda b: {}, "embryologist_id", "technician"),
    ("POST", "/lab/embryos/{embryo}/observations", lambda b: {"observation_date": D, "day_number": 7},
     "embryologist_id", "technician"),
    ("PUT", "/opu-sessions/{opu}", lambda b: {}, "donor_id", "donor"),
    ("PUT", "/ivf-batches/{ivf}", lambda b: {}, "opu_id", "opu"),
    ("PUT", "/embryos/{embryo}", lambda b: {}, "donor_id", "donor"),
    ("PUT", "/transfers/{transfer}", lambda b: {}, "laboratory_id", "laboratory"),
    ("PUT", "/recipients/{recipient}", lambda b: {}, "laboratory_id", "laboratory"),
    ("PUT", "/protocol-logs/{log}", lambda b: {}, "transfer_id", "transfer"),
    ("PATCH", "/vet/enrollments/{enrollment}", lambda b: {}, "transfer_id", "transfer"),
    ("PATCH", "/lab/ivm-batches/{ivm}", lambda b: {}, "embryologist_id", "technician"),
]


def discard_refused_changes(db_session):
    """The test client shares one session across requests; a real request's session is closed after a refusal."""
    for instance in list(db_session.new):
        if instance in db_session:  # an expunge cascades: a session's donor rows leave with it
            db_session.expunge(instance)
    for instance in list(db_session.dirty):
        db_session.expire(instance)


@pytest.mark.parametrize("method,path,base,field,kind", WRITES, ids=[f"{w[0]} {w[1]} {w[3]}" for w in WRITES])
def test_a_write_cannot_point_at_another_organizations_record(client, db_session, orgs, method, path, base, field,
                                                              kind):
    b = orgs["b"]
    url = path.format(**b)

    foreign = client.request(method, url, headers=orgs["b_headers"], json={**base(b), field: orgs["a"][kind]})
    discard_refused_changes(db_session)
    # Most routes now get the session-wide check (422); a few already checked this link themselves and keep their
    # own wording ("... a technician in your organization", 404 "Transfer not found in your organization").
    assert foreign.status_code in (404, 422), foreign.text
    assert "in your organization" in foreign.json()["detail"]

    # A missing record is refused with exactly the same answer, so the error says nothing about organization A.
    missing = client.request(method, url, headers=orgs["b_headers"], json={**base(b), field: 999999})
    discard_refused_changes(db_session)
    # Every answer carries its own request id (SEC-18); the rest must be the same.

    def answer(r):
        return r.status_code, {k: v for k, v in r.json().items() if k != "request_id"}
    assert answer(missing) == answer(foreign)

    own = client.request(method, url, headers=orgs["b_headers"], json={**base(b), field: b[kind]})
    assert own.status_code in (200, 201), own.text


def test_another_organizations_donor_tag_cannot_be_read_through_a_link(client, orgs):
    refused = client.post("/embryos/", headers=orgs["b_headers"], json={"origin": "Brought in", "donor_id": orgs["a"]["donor"]})
    assert refused.status_code == 422
    inventory = client.get("/lab/inventory", headers=orgs["b_headers"])
    assert inventory.status_code == 200
    assert orgs["a"]["donor_tag"] not in inventory.text


def test_imports_and_scripts_are_held_to_the_same_rule(db_session, orgs):
    """The rule sits on the session, so writes that bypass the API (importers, scripts) are covered too."""
    db_session.add(Embryo(organization_id=orgs["b_id"], donor_id=orgs["a"]["donor"]))
    with pytest.raises(CrossOrganizationReference):
        db_session.flush()


def test_a_parent_assigned_as_an_object_is_checked_too(db_session, orgs):
    donor_a = db_session.get(OPUSession, orgs["a"]["opu"]).donor
    db_session.add(OPUSession(organization_id=orgs["b_id"], donor=donor_a, opu_date=DAY))
    with pytest.raises(CrossOrganizationReference):
        db_session.flush()
