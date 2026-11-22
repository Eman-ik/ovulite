"""Regression: the transfer and lab rules ported in PLAN step 1.1 (from `19ac319` and `32b1c5f`), as adapted here.

The SRS rules: a transfer without a recipient is refused (BR4.3); an embryo already Transferred, or already in a
transfer record, cannot be transferred again (BR4.2); an IVF batch comes from an IVM batch of its own OPU session
(BR3.5). Two adaptations are checked too: the CL measure stays optional (the SRS does not require it), and editing a
transfer whose own embryo is Transferred still works, because only a change of embryo is checked.
"""
import uuid
from tests.et_numbers import next_et_number


def _post(client, headers, url, body, expected=201):
    response = client.post(url, headers=headers, json=body)
    assert response.status_code == expected, response.text
    return response.json()


def _transfer(**fields):
    """A new transfer body: every new transfer carries a unique ET number (SRS FR2.3)."""
    return {"et_number": next_et_number(), **fields}


def _recipient(client, headers):
    return _post(client, headers, "/recipients/", {"tag_id": f"RULE-{uuid.uuid4().hex[:8]}"})["recipient_id"]


def _embryo(client, headers, **fields):
    return _post(client, headers, "/embryos/", {"stage": 7, "grade": 1, "origin": "Brought in", **fields})["embryo_id"]


def _opu_with_ivm(client, headers, tag):
    donor = _post(client, headers, "/donors/", {"tag_id": tag, "breed": "Holstein"})
    opu = _post(client, headers, "/opu-sessions/", {"donor_id": donor["donor_id"], "opu_date": "2026-01-10"})
    response = client.post(f"/lab/opu-sessions/{opu['opu_id']}/ivm-batches", headers=headers,
                           json={"ivm_date": "2026-01-10", "oocytes_in": 8, "mature_oocytes_out": 6})
    assert response.status_code in (200, 201), response.text
    return opu["opu_id"], response.json()["ivm_batch_id"]


def test_a_new_transfer_needs_a_recipient_but_not_a_cl_measure(client, auth_headers):
    refused = client.post("/transfers/", headers=auth_headers, json=_transfer(et_date="2026-02-01"))
    assert refused.status_code == 422
    assert [e["loc"][-1] for e in refused.json()["detail"]] == ["recipient_id"], refused.text
    _post(client, auth_headers, "/transfers/", _transfer(**{"et_date": "2026-02-01", "recipient_id": _recipient(client, auth_headers)}))


def test_an_embryo_goes_into_one_transfer_only(client, auth_headers):
    embryo = _embryo(client, auth_headers)
    first = _post(client, auth_headers, "/transfers/", _transfer(**{"et_date": "2026-02-01", "recipient_id": _recipient(client, auth_headers), "embryo_id": embryo}))
    _post(client, auth_headers, "/transfers/", _transfer(**{"et_date": "2026-02-02", "recipient_id": _recipient(client, auth_headers), "embryo_id": embryo}), expected=409)

    other = _post(client, auth_headers, "/transfers/", _transfer(**{"et_date": "2026-02-03", "recipient_id": _recipient(client, auth_headers)}))
    moved = client.put(f"/transfers/{other['transfer_id']}", headers=auth_headers, json={"embryo_id": embryo})
    assert moved.status_code == 409, "re-pointing another transfer at a used embryo is refused too"
    assert first["embryo_id"] == embryo


def test_a_transferred_embryo_is_refused(client, auth_headers):
    embryo = _embryo(client, auth_headers, status="Transferred")
    _post(client, auth_headers, "/transfers/", _transfer(**{"et_date": "2026-02-01", "recipient_id": _recipient(client, auth_headers), "embryo_id": embryo}), expected=409)


def test_a_transfer_whose_embryo_is_transferred_stays_editable(client, auth_headers):
    embryo = _embryo(client, auth_headers)
    transfer = _post(client, auth_headers, "/transfers/", _transfer(**{"et_date": "2026-02-01", "recipient_id": _recipient(client, auth_headers), "embryo_id": embryo}))
    assert client.put(f"/embryos/{embryo}", headers=auth_headers, json={"status": "Transferred"}).status_code == 200
    # The form sends the embryo it already has; that is not a second use of it.
    edited = client.put(f"/transfers/{transfer['transfer_id']}", headers=auth_headers,
                        json={"embryo_id": embryo, "assistant_name": "edited"})
    assert edited.status_code == 200, edited.text


def test_an_ivf_batch_needs_an_ivm_batch_of_its_own_session(client, auth_headers):
    opu, ivm = _opu_with_ivm(client, auth_headers, "RULE-DONOR-1")
    other_opu, other_ivm = _opu_with_ivm(client, auth_headers, "RULE-DONOR-2")
    _post(client, auth_headers, "/ivf-batches/", {"opu_id": opu}, expected=422)
    _post(client, auth_headers, "/ivf-batches/", {"opu_id": opu, "ivm_batch_id": other_ivm}, expected=422)
    batch = _post(client, auth_headers, "/ivf-batches/", {"opu_id": opu, "ivm_batch_id": ivm})

    # Editing other fields works; moving the batch to another session's IVM batch does not.
    assert client.put(f"/ivf-batches/{batch['ivf_batch_id']}", headers=auth_headers,
                      json={"blastocysts": 3}).status_code == 200
    assert client.put(f"/ivf-batches/{batch['ivf_batch_id']}", headers=auth_headers,
                      json={"ivm_batch_id": other_ivm}).status_code == 422
    assert other_opu != opu


def test_an_embryo_links_only_to_a_batch_of_its_own_session(client, auth_headers):
    opu, ivm = _opu_with_ivm(client, auth_headers, "RULE-DONOR-3")
    other_opu, _ = _opu_with_ivm(client, auth_headers, "RULE-DONOR-4")
    batch = _post(client, auth_headers, "/ivf-batches/", {"opu_id": opu, "ivm_batch_id": ivm})["ivf_batch_id"]
    _post(client, auth_headers, "/embryos/", {"opu_id": other_opu, "ivf_batch_id": batch}, expected=422)
    linked = _post(client, auth_headers, "/embryos/", {"ivf_batch_id": batch})
    assert linked["opu_id"] == opu, "a batch given without a session takes the batch's session"
