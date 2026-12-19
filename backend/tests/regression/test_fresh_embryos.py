"""Regression: fresh embryos recorded by hand from their IVF batch, with their lineage (SRS FR3.4, BR3.4; demo critical
path step 16, DEC-107; the owner's choice of 18 November: entered on a form, no camera).

Before: no screen recorded a fresh embryo from its batch, and an embryo linked to a batch could carry any donor, sire
or OPU date, even one of another batch, or a single donor for a pooled session.
"""
from datetime import date

import pytest

from app.models.donor import Donor
from app.models.embryo import Embryo
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.opu_session_donor import OPUSessionDonor
from app.models.sire import Sire

from .two_organizations import add_organization

DAY = date(2026, 3, 2)


@pytest.fixture
def lab(db_session, admin_org_id):
    org = admin_org_id
    donor, other_donor = Donor(organization_id=org, tag_id="FE-D1"), Donor(organization_id=org, tag_id="FE-D2")
    sire, other_sire = Sire(organization_id=org, name="FE-S1"), Sire(organization_id=org, name="FE-S2")
    db_session.add_all([donor, other_donor, sire, other_sire])
    db_session.flush()
    single = OPUSession(organization_id=org, donor_id=donor.donor_id, opu_date=DAY)
    pooled = OPUSession(organization_id=org, opu_date=DAY)
    db_session.add_all([single, pooled])
    db_session.flush()
    db_session.add_all([OPUSessionDonor(organization_id=org, opu_id=pooled.opu_id, donor_id=d.donor_id, position=n)
                        for n, d in enumerate((donor, other_donor), 1)])
    batch = IVFBatch(organization_id=org, opu_id=single.opu_id, sire_id=sire.sire_id, ivf_date=DAY)
    pooled_batch = IVFBatch(organization_id=org, opu_id=pooled.opu_id, sire_id=sire.sire_id, ivf_date=DAY)
    db_session.add_all([batch, pooled_batch])
    db_session.flush()
    return {"donor": donor, "other_donor": other_donor, "sire": sire, "other_sire": other_sire, "single": single,
            "batch": batch, "pooled_batch": pooled_batch}


def _record(client, h, batch_id, *embryos, expected=201):
    response = client.post(f"/lab/ivf-batches/{batch_id}/embryos", headers=h, json={"embryos": list(embryos)})
    assert response.status_code == expected, response.text
    return response.json()


def test_fr3_4_fresh_embryos_are_recorded_from_their_batch_with_its_lineage(client, auth_headers, lab):
    b = lab["batch"]
    rows = _record(client, auth_headers, b.ivf_batch_id, {"stage": 7, "grade": 1, "status": "Transferable"},
                   {"stage": 6, "grade": 2}, {"stage": 5, "status": "Discarded", "discarded_reason": "Degenerated"})
    assert [(r["stage"], r["grade"], r["status"]) for r in rows] == [(7, 1, "Transferable"), (6, 2, "In Culture"),
                                                                     (5, None, "Discarded")]
    for r in rows:
        assert (r["ivf_batch_id"], r["opu_id"], r["donor_id"], r["sire_id"], r["opu_date"], r["fresh_or_frozen"]) == (
            b.ivf_batch_id, lab["single"].opu_id, lab["donor"].donor_id, lab["sire"].sire_id, DAY.isoformat(), "Fresh")


def test_br3_4_an_embryo_of_a_pooled_session_has_mixed_lineage(client, auth_headers, lab):
    rows = _record(client, auth_headers, lab["pooled_batch"].ivf_batch_id, {"stage": 7, "grade": 1})
    assert rows[0]["donor_id"] is None and rows[0]["sire_id"] == lab["sire"].sire_id


def test_br3_4_a_pooled_session_that_still_names_a_donor_passes_on_none(client, auth_headers, db_session, admin_org_id, lab):
    """A session saved with one donor and given a second later is pooled, though its row still names the first: its
    embryos still have no single donor."""
    session = OPUSession(organization_id=admin_org_id, donor_id=lab["donor"].donor_id, opu_date=DAY)
    db_session.add(session)
    db_session.flush()  # the listener links the named donor first
    db_session.add(OPUSessionDonor(organization_id=admin_org_id, opu_id=session.opu_id,
                                   donor_id=lab["other_donor"].donor_id, position=2))
    batch = IVFBatch(organization_id=admin_org_id, opu_id=session.opu_id, sire_id=lab["sire"].sire_id, ivf_date=DAY)
    db_session.add(batch)
    db_session.flush()
    db_session.expire(session)
    assert session.pooled and session.donor_id == lab["donor"].donor_id
    rows = _record(client, auth_headers, batch.ivf_batch_id, {"stage": 7, "grade": 1})
    assert rows[0]["donor_id"] is None


@pytest.mark.parametrize("embryo, says", [
    ({"stage": 7, "grade": 4, "status": "Transferable"}, None),  # quality is graded 1 to 3 (DEC-155)
    ({"stage": 7, "grade": 2, "status": "Discarded"}, "reason it was discarded"),
    ({"stage": 7, "grade": 2, "status": "Frozen"}, None),  # only fresh statuses here; frozen ones go to the bank
    ({"stage": 10, "grade": 2}, None),
    ({"stage": 7, "grade": 2, "donor_id": 1}, None),  # the lineage is not the caller's to give
])
def test_fr3_4_the_form_refuses_what_an_embryo_cannot_be(client, auth_headers, lab, embryo, says):
    body = _record(client, auth_headers, lab["batch"].ivf_batch_id, embryo, expected=422)
    if says:
        assert says in body["detail"]


def test_fr3_4_another_organizations_batch_is_not_found(client, auth_headers, db_session):
    other = add_organization(db_session, "fe-other")
    session = OPUSession(organization_id=other.organization_id, opu_date=DAY)
    db_session.add(session)
    db_session.flush()
    batch = IVFBatch(organization_id=other.organization_id, opu_id=session.opu_id, ivf_date=DAY)
    db_session.add(batch)
    db_session.flush()
    _record(client, auth_headers, batch.ivf_batch_id, {"stage": 7}, expected=404)


def test_br3_4_an_embryo_linked_to_a_batch_cannot_carry_another_lineage(client, auth_headers, lab, db_session):
    b = lab["batch"]

    def create(**fields):
        return client.post("/embryos/", headers=auth_headers, json={"ivf_batch_id": b.ivf_batch_id, "stage": 7, **fields})

    filled = create()
    assert filled.status_code == 201, filled.text
    assert (filled.json()["donor_id"], filled.json()["sire_id"], filled.json()["opu_date"]) == (
        lab["donor"].donor_id, lab["sire"].sire_id, DAY.isoformat())
    assert "does not agree" in create(donor_id=lab["other_donor"].donor_id).json()["detail"]
    assert "does not agree" in create(sire_id=lab["other_sire"].sire_id).json()["detail"]
    assert "does not agree" in create(opu_date="2026-03-09").json()["detail"]
    pooled = client.post("/embryos/", headers=auth_headers, json={"ivf_batch_id": lab["pooled_batch"].ivf_batch_id,
                                                                  "donor_id": lab["donor"].donor_id})
    assert pooled.status_code == 422 and "mixed lineage" in pooled.json()["detail"]

    embryo = db_session.get(Embryo, filled.json()["embryo_id"])
    moved = client.put(f"/embryos/{embryo.embryo_id}", headers=auth_headers, params={"version": embryo.version},
                       json={"donor_id": lab["other_donor"].donor_id})
    assert moved.status_code == 422 and "does not agree" in moved.json()["detail"]


def test_br3_4_an_embryo_with_no_batch_keeps_what_it_was_given(client, auth_headers, lab):
    created = client.post("/embryos/", headers=auth_headers, json={"origin": "Brought in", "donor_id": lab["other_donor"].donor_id, "stage": 7})
    assert created.status_code == 201 and created.json()["donor_id"] == lab["other_donor"].donor_id
