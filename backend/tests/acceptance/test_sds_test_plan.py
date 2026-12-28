"""The SDS test plan (sections 5.1 to 5.4) as executable tests, each naming the SRS requirement it checks.

Ported in PLAN step 1.1 from `8a28345` on integration/inshal, adapted to this branch: five roles, sign-up approval,
one organization, and the rules the owner set (DEC-82, DEC-85, DEC-86). Each test is named for its plan ID
(``test_U3_2_...``) and its docstring names the SRS requirement, so a result can be read against both documents.

What is not brought, and why:
  * U2-2 (an ET record without a CL measure is refused): the SRS does not require the CL measure (DEC-86), so the
    test would check a rule the project does not have.
  * I5-1 and I5-2 only re-ran F6-2 and F6-3; those two carry both plan IDs instead.
  * The upstream "login after revocation" fix and its tests: tokens here end through a session id and a password
    fingerprint, not a timestamp, so the defect cannot occur; resets and password changes are covered in
    ``tests/regression/test_account_security.py``.

A requirement not built yet is a strict expected failure naming its PLAN step: it fails the run the day it is built,
until the marker is removed. Prediction tests need a trained model and grading tests need an installed grading model
(on hold, DEC-78); without one they are skipped, as the other model tests are.
"""

from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.prediction import Prediction
from app.models.user import User
from app.schemas.et_transfer import ETTransferCreate
from app.schemas.user import UserCreate
from tests.regression.two_organizations import PASSWORD, add_user
from tests.et_numbers import next_et_number

pytestmark = pytest.mark.acceptance
TODAY = date.today().isoformat()
IMAGE = Path(__file__).resolve().parents[3] / "docs" / "Blastocystimages" / "Blastocyst images" / "blq1.jpg"


def known_gap(requirement: str, plan_step: str):
    return pytest.mark.xfail(strict=True, reason=f"{requirement} is not built yet; PLAN step {plan_step}")


# ── helpers ────────────────────────────────────────────────────────────────

def _tag(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:6]}".upper()


def _mkuser(db, admin_org_id, role: str, username: str | None = None) -> str:
    username = username or f"sds_{role}_{uuid.uuid4().hex[:6]}"
    add_user(db, admin_org_id, username, role)
    db.commit()
    return username


# DEC-178 (10 December 2026): the OPU is recorded by the veterinarian or an administrator, not the laboratory. A chain
# the laboratory records starts from an OPU its organization's veterinarian recorded: each embryologist's headers
# remember one veterinarian's, which `_opu` uses.
_OPU_BY = {}


def _h(client, db, admin_org_id, role: str) -> dict:
    user = _mkuser(db, admin_org_id, role)
    r = client.post("/auth/login", data={"username": user, "password": PASSWORD})
    assert r.status_code == 200, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    if role == "embryologist":
        _OPU_BY[headers["Authorization"]] = _h(client, db, admin_org_id, "veterinarian")
    return headers


def _ok(r, *codes):
    codes = codes or (200, 201)
    assert r.status_code in codes, f"{r.status_code}: {r.text[:300]}"
    return r.json()


def _donor(client, h):
    return _ok(client.post("/donors/", headers=h, json={"tag_id": _tag("DNR")}), 201)


def _sire(client, h):
    return _ok(client.post("/sires/", headers=h, json={"name": _tag("SIRE")}), 201)


def _opu(client, h, donor_id, oocytes=10):
    h = _OPU_BY.get(h.get("Authorization"), h)  # DEC-178: the veterinarian records it
    return _ok(client.post("/opu-sessions/", headers=h, json={
        "donor_id": donor_id, "opu_date": TODAY, "oocytes_recovered": oocytes}), 201)


def _ivm(client, h, opu_id):
    return _ok(client.post(f"/lab/opu-sessions/{opu_id}/ivm-batches", headers=h, json={
        "ivm_date": TODAY, "oocytes_in": 9, "mature_oocytes_out": 6}))


def _ivf(client, h, opu_id, ivm_id=None, sire_id=None):
    body = {"opu_id": opu_id, "ivf_date": TODAY, "oocytes_used": 6, "mature_oocytes": 6}
    if ivm_id is not None:
        body["ivm_batch_id"] = ivm_id
    if sire_id is not None:
        body["sire_id"] = sire_id
    return client.post("/ivf-batches/", headers=h, json=body)


def _embryo(client, h, ivf_id, **extra):
    body = {"ivf_batch_id": ivf_id, "opu_date": TODAY, "stage": 7, "fresh_or_frozen": "Fresh", "status": "Transferable"}
    body.update(extra)
    return client.post("/embryos/", headers=h, json=body)


def _recipient(client, h):
    return _ok(client.post("/recipients/", headers=h, json={"tag_id": _tag("RCP")}), 201)


def _et(client, h, embryo_id, recipient_id, cl=18.0, **extra):
    body = {"et_number": next_et_number(), "et_date": TODAY, "embryo_id": embryo_id, "recipient_id": recipient_id,
            "cl_measure_mm": cl}
    body.update(extra)
    return client.post("/transfers/", headers=h, json=body)


def _pc(client, h, transfer_id, result):
    # A check on the transfer's own day: confirmed, as a person would (DEC-206).
    return client.post(f"/vet/transfers/{transfer_id}/pregnancy-checks", headers=h, params={"confirm_early_check": True},
                       json={"check_date": TODAY, "result": result})


def _full_chain(client, h):
    """Donor -> OPU -> IVM -> IVF -> embryo, with a sire, recorded by the lab. Returns the records."""
    donor = _donor(client, h)
    sire = _sire(client, h)
    opu = _opu(client, h, donor["donor_id"])
    ivm = _ivm(client, h, opu["opu_id"])
    ivf = _ok(_ivf(client, h, opu["opu_id"], ivm_id=ivm["ivm_batch_id"], sire_id=sire["sire_id"]), 201)
    emb = _ok(_embryo(client, h, ivf["ivf_batch_id"], donor_id=donor["donor_id"], sire_id=sire["sire_id"]), 201)
    return {"donor": donor, "sire": sire, "opu": opu, "ivm": ivm, "ivf": ivf, "embryo": emb}


def _lab_and_vet(client, db, org):
    return _h(client, db, org, "embryologist"), _h(client, db, org, "veterinarian")


def _transfer(client, db, org):
    """A lab-made embryo transferred by a veterinarian. Returns (lab headers, vet headers, chain, transfer)."""
    lab, vet = _lab_and_vet(client, db, org)
    chain = _full_chain(client, lab)
    tr = _ok(_et(client, vet, chain["embryo"]["embryo_id"], _recipient(client, vet)["recipient_id"]), 201)
    return lab, vet, chain, tr


# Valid ET data for an estimate: every key input of SRS FR5.22 entered.
FULL_ET = {"cl_measure_mm": 18, "embryo_stage": 7, "fresh_or_frozen": "Fresh", "protocol_name": "CIDR", "heat_day": 7}


def _predict_or_skip(client, h, **body):
    r = client.post("/predict/pregnancy", headers=h, json=body)
    if r.status_code == 503:
        pytest.skip("no trained pregnancy model in this checkout (model files are not in git, PLAN 6.1)")
    return r


def _grade_or_skip(client, h, embryo_id, name, content, content_type):
    r = client.post(f"/grade/embryo/{embryo_id}", headers=h, files={"image": (name, content, content_type)})
    if r.status_code == 503:
        pytest.skip("no grading model installed (the grader is on hold, DEC-78)")
    return r


def _image_or_skip() -> bytes:
    if not IMAGE.exists():
        pytest.skip("blastocyst images are not unpacked (docs/RUNNING.md §9)")
    return IMAGE.read_bytes()


# ══════════════════════════════════════════════════════════════════════════
# 5.1 Unit testing
# ══════════════════════════════════════════════════════════════════════════

def test_U1_1_valid_email_accepted():
    """SDS U1-1 · SRS FR1.11: a well-formed email address is accepted."""
    assert UserCreate(username="abc", password=PASSWORD, email="abc@gmail.com").email == "abc@gmail.com"


def test_U1_2_email_without_at_sign_rejected():
    """SDS U1-2 · SRS FR1.11: an address without "@" is refused."""
    with pytest.raises(ValidationError):
        UserCreate(username="abc", password=PASSWORD, email="abc.gmail.com")


def test_U1_3_empty_email_rejected():
    """SDS U1-3 · SRS FR1.11: an empty address is refused."""
    with pytest.raises(ValidationError):
        UserCreate(username="abc", password=PASSWORD, email="")


def test_U2_1_complete_et_record_validates():
    """SDS U2-1 · SRS FR4.3: a transfer with all its values validates."""
    ETTransferCreate(et_date=date.today(), cl_measure_mm=18, recipient_id=1, embryo_id=1)


def test_U2_3_negative_cl_measure_rejected():
    """SDS U2-3 · SRS DR-1: a CL of -5 mm is outside 0-50 mm and refused."""
    with pytest.raises(ValidationError):
        ETTransferCreate(et_date=date.today(), cl_measure_mm=-5)


def test_U3_1_ivm_created_after_valid_opu(client, db_session, admin_org_id):
    """SDS U3-1 · SRS FR3.2: an IVM batch is recorded against its OPU session."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    opu = _opu(client, h, _donor(client, h)["donor_id"])
    assert _ivm(client, h, opu["opu_id"])["opu_id"] == opu["opu_id"]


def test_U3_2_ivf_without_ivm_rejected(client, db_session, admin_org_id):
    """SDS U3-2 · SRS FR3.5 (BR3.5): an IVF batch with no IVM batch skips a stage and is refused."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    opu = _opu(client, h, _donor(client, h)["donor_id"])
    assert _ivf(client, h, opu["opu_id"]).status_code == 422


def test_U3_3_embryo_created_after_completed_ivf(client, db_session, admin_org_id):
    """SDS U3-3 · SRS FR3.4: an embryo is recorded against its IVF batch."""
    chain = _full_chain(client, _h(client, db_session, admin_org_id, "embryologist"))
    assert chain["embryo"]["ivf_batch_id"] == chain["ivf"]["ivf_batch_id"]


def test_U4_1_available_embryo_accepted_for_et(client, db_session, admin_org_id):
    """SDS U4-1 · SRS FR4.2: an embryo the lab marked Transferable is accepted for a transfer.

    The plan says "Available"; the code's word is "Transferable" (which word stays is PLAN 3.2).
    """
    lab, vet = _lab_and_vet(client, db_session, admin_org_id)
    chain = _full_chain(client, lab)
    emb = _ok(client.patch(f"/lab/embryos/{chain['embryo']['embryo_id']}/status", headers=lab,
                           json={"status": "Transferable"}), 200)
    _ok(_et(client, vet, emb["embryo_id"], _recipient(client, vet)["recipient_id"]), 201)


def test_U4_2a_transferred_embryo_rejected_for_et(client, db_session, admin_org_id):
    """SDS U4-2 · SRS FR4.2 (BR4.2): an embryo already marked Transferred is refused."""
    lab, vet = _lab_and_vet(client, db_session, admin_org_id)
    chain = _full_chain(client, lab)
    _ok(client.patch(f"/lab/embryos/{chain['embryo']['embryo_id']}/status", headers=lab,
                     json={"status": "Transferred"}), 200)
    r = _et(client, vet, chain["embryo"]["embryo_id"], _recipient(client, vet)["recipient_id"])
    assert r.status_code == 409


def test_U4_2b_same_embryo_cannot_join_two_transfers(client, db_session, admin_org_id):
    """SDS U4-2 · SRS FR4.2, FR4.7: an embryo already in a transfer cannot be used in a second one."""
    lab, vet = _lab_and_vet(client, db_session, admin_org_id)
    chain = _full_chain(client, lab)
    _ok(_et(client, vet, chain["embryo"]["embryo_id"], _recipient(client, vet)["recipient_id"]), 201)
    assert _et(client, vet, chain["embryo"]["embryo_id"], _recipient(client, vet)["recipient_id"]).status_code == 409


# ══════════════════════════════════════════════════════════════════════════
# 5.2 Functional testing
# ══════════════════════════════════════════════════════════════════════════

def _sign_in(client, username, password=PASSWORD):
    return client.post("/auth/login", data={"username": username, "password": password})


def test_F1_1_admin_login_and_access(client, db_session, admin_org_id):
    """SDS F1-1 · SRS FR1.1, FR1.4: an administrator signs in and reaches user management and the dashboard."""
    r = _sign_in(client, _mkuser(db_session, admin_org_id, "admin", "admin1"))
    h = {"Authorization": f"Bearer {_ok(r, 200)['access_token']}"}
    assert client.get("/auth/me", headers=h).json()["role"] == "admin"
    assert client.get("/admin/users", headers=h).status_code == 200
    assert client.get("/dashboard/kpis", headers=h).status_code == 200


def test_F1_2_embryologist_login_and_access(client, db_session, admin_org_id):
    """SDS F1-2 · SRS FR1.4: an embryologist records lab work and is refused user management. Since DEC-178 the OPU is
    the veterinarian's: the embryologist reads it and takes its oocytes on."""
    r = _sign_in(client, _mkuser(db_session, admin_org_id, "embryologist", "emb1"))
    h = {"Authorization": f"Bearer {_ok(r, 200)['access_token']}"}
    donor = _donor(client, h)
    vet = _h(client, db_session, admin_org_id, "veterinarian")
    opu = _ok(client.post("/opu-sessions/", headers=vet, json={"donor_id": donor["donor_id"], "opu_date": TODAY}), 201)
    assert client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": TODAY}).status_code == 403
    assert client.get(f"/opu-sessions/{opu['opu_id']}", headers=h).status_code == 200
    _ivm(client, h, opu["opu_id"])
    assert client.get("/admin/users", headers=h).status_code == 403


def test_F1_3_veterinarian_login_and_access(client, db_session, admin_org_id):
    """SDS F1-3 · SRS FR1.4, DEC-82 and DEC-178: a veterinarian records recipients, transfers and the OPU, and no lab work."""
    r = _sign_in(client, _mkuser(db_session, admin_org_id, "veterinarian", "vet1"))
    h = {"Authorization": f"Bearer {_ok(r, 200)['access_token']}"}
    assert client.post("/recipients/", headers=h, json={"tag_id": _tag("RCP")}).status_code == 201
    donor = _donor(client, _h(client, db_session, admin_org_id, "admin"))
    opu = _ok(client.post("/opu-sessions/", headers=h, json={"donor_id": donor["donor_id"], "opu_date": TODAY}), 201)
    assert client.post(f"/lab/opu-sessions/{opu['opu_id']}/ivm-batches", headers=h, json={"ivm_date": TODAY}).status_code == 403
    assert client.get("/ivf-batches/", headers=h).status_code == 403


def test_F1_4_wrong_password_rejected(client, db_session, admin_org_id):
    """SDS F1-4 · SRS FR1.15: a wrong password gets the same answer as an unknown user, and no access."""
    wrong = _sign_in(client, _mkuser(db_session, admin_org_id, "admin", "admin1"), "wrong-password")
    unknown = _sign_in(client, "nobody_by_this_name", "wrong-password")
    # Every answer carries its own request id (SEC-18); the rest must be the same.

    def answer(r):
        return r.status_code, {k: v for k, v in r.json().items() if k != "request_id"}
    assert answer(wrong) == answer(unknown) == (401, {"detail": "Invalid username or password"})
    assert wrong.json()["detail"] == "Invalid username or password"


def test_F2_1_create_donor(client, db_session, admin_org_id):
    """SDS F2-1 · SRS FR2.1: a donor record is saved with its tag."""
    donor = _donor(client, _h(client, db_session, admin_org_id, "embryologist"))
    assert donor["donor_id"] and donor["tag_id"].startswith("DNR-")


def test_F2_2_search_donor_by_tag(client, db_session, admin_org_id):
    """SDS F2-2 · SRS FR2.7: searching by an existing donor tag finds it."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    donor = _donor(client, h)
    body = _ok(client.get("/donors/", headers=h, params={"search": donor["tag_id"]}), 200)
    assert donor["donor_id"] in [d["donor_id"] for d in body["items"]]


def test_F2_3_open_case_history(client, db_session, admin_org_id):
    """SDS F2-3 · SRS FR2.10: a case shows its linked donor, recipient and embryo stage."""
    lab, _vet, _chain, tr = _transfer(client, db_session, admin_org_id)
    case = _ok(client.get(f"/cases/{tr['transfer_id']}", headers=lab), 200)
    assert case["donor"] is not None and case["recipient"] is not None
    assert case["embryo_stage"] == 7


def test_F2_4_duplicate_tag_rejected(client, db_session, admin_org_id):
    """SDS F2-4 · SRS FR2.1: a second donor with the same tag is refused."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    tag = _tag("DUP")
    _ok(client.post("/donors/", headers=h, json={"tag_id": tag}), 201)
    assert client.post("/donors/", headers=h, json={"tag_id": tag}).status_code == 409


def test_F3_1_create_opu_session(client, db_session, admin_org_id):
    """SDS F3-1 · SRS FR3.1: an OPU session is saved against its donor."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    donor = _donor(client, h)
    assert _opu(client, h, donor["donor_id"])["donor_id"] == donor["donor_id"]


def test_F3_2_create_ivm_linked_to_opu(client, db_session, admin_org_id):
    """SDS F3-2 · SRS FR3.2: an IVM batch is linked to its OPU session."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    opu = _opu(client, h, _donor(client, h)["donor_id"])
    assert _ivm(client, h, opu["opu_id"])["opu_id"] == opu["opu_id"]


def test_F3_3_create_ivf_linked_to_ivm(client, db_session, admin_org_id):
    """SDS F3-3 · SRS FR3.3: an IVF batch is linked to its IVM batch."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    opu = _opu(client, h, _donor(client, h)["donor_id"])
    ivm = _ivm(client, h, opu["opu_id"])
    assert _ok(_ivf(client, h, opu["opu_id"], ivm_id=ivm["ivm_batch_id"]), 201)["ivm_batch_id"] == ivm["ivm_batch_id"]


def test_F3_4_embryos_linked_to_ivf(client, db_session, admin_org_id):
    """SDS F3-4 · SRS FR3.4: embryos are linked to their IVF batch."""
    chain = _full_chain(client, _h(client, db_session, admin_org_id, "embryologist"))
    assert chain["embryo"]["ivf_batch_id"] == chain["ivf"]["ivf_batch_id"]


def test_F3_5_stage_out_of_order_gives_error(client, db_session, admin_org_id):
    """SDS F3-5 · SRS FR3.5 (BR3.5): an IVF batch from another session's IVM batch is out of order and refused."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    opu = _opu(client, h, _donor(client, h)["donor_id"])
    other_ivm = _ivm(client, h, _opu(client, h, _donor(client, h)["donor_id"])["opu_id"])
    assert _ivf(client, h, opu["opu_id"], ivm_id=other_ivm["ivm_batch_id"]).status_code == 422


def test_F4_1_valid_et_data_gives_prediction(client, db_session, admin_org_id):
    """SDS F4-1 · SRS FR5.3: valid ET data (CL 18 mm, stage 7, fresh, a protocol, heat day 7) give a probability and a
    band. CL and stage alone leave three key inputs missing, which FR5.22 refuses (PLAN 2.4)."""
    body = _ok(_predict_or_skip(client, _h(client, db_session, admin_org_id, "veterinarian"), **FULL_ET), 200)
    assert 0.0 <= body["probability"] <= 1.0 and body["risk_band"]


def test_F4_2_incomplete_prediction_input_rejected(client, db_session, admin_org_id):
    """SDS F4-2 · SRS FR5.1: a request without the CL measure, a required input, is refused, not predicted.

    Not FR5.22, which is about listing missing optional inputs and refusing past a number of them (PLAN 2.4).
    """
    r = _predict_or_skip(client, _h(client, db_session, admin_org_id, "veterinarian"), embryo_stage=7)
    assert r.status_code == 422


def test_F4_3_invalid_prediction_input_blocked(client, db_session, admin_org_id):
    """SDS F4-3 · SRS FR5.1, DR-1: a CL of -5 mm is refused and no prediction is stored."""
    h = _h(client, db_session, admin_org_id, "veterinarian")
    before = db_session.query(Prediction).count()
    assert client.post("/predict/pregnancy", headers=h, json={"cl_measure_mm": -5, "embryo_stage": 7}).status_code == 422
    assert db_session.query(Prediction).count() == before


def test_F5_1_upload_valid_image(client, db_session, admin_org_id):
    """SDS F5-1 · SRS FR6.1: a JPEG of an embryo is accepted and stored against it."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    chain = _full_chain(client, h)
    r = client.post("/grade/upload", headers=h, data={"embryo_id": str(chain["embryo"]["embryo_id"])},
                    files={"image": ("blq1.jpg", _image_or_skip(), "image/jpeg")})
    assert "image_id" in _ok(r, 200)


def test_F5_2_grade_valid_image(client, db_session, admin_org_id):
    """SDS F5-2 · SRS FR6.4: a valid image gets an answer and its probabilities (option A: poor or usable,
    DEC-107 step 14)."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    chain = _full_chain(client, h)
    body = _ok(_grade_or_skip(client, h, chain["embryo"]["embryo_id"], "blq1.jpg", _image_or_skip(), "image/jpeg"), 200)
    assert body["answer"] in ("poor", "usable") and body["predicted_grade"] is None and body["probabilities"]


def test_F5_3_unsupported_file_rejected(client, db_session, admin_org_id):
    """SDS F5-3 · SRS FR6.1: a file that is not a JPEG or PNG image is refused."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    chain = _full_chain(client, h)
    r = client.post("/grade/upload", headers=h, data={"embryo_id": str(chain["embryo"]["embryo_id"])},
                    files={"image": ("notes.txt", b"this is not an image", "text/plain")})
    assert r.status_code in (400, 415, 422), f"a text file was accepted as an embryo image ({r.status_code})"


def test_F5_4_save_grade_linked_to_embryo(client, db_session, admin_org_id):
    """SDS F5-4 · SRS FR6.5: the AI result is saved against the embryo, and the embryologist's grade is untouched."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    emb_id = _full_chain(client, h)["embryo"]["embryo_id"]
    _ok(client.put(f"/embryos/{emb_id}", headers=h, json={"grade": 2}), 200)
    _ok(_grade_or_skip(client, h, emb_id, "blq1.jpg", _image_or_skip(), "image/jpeg"), 200)
    cmp = _ok(client.get(f"/grade/embryo/{emb_id}/assessments", headers=h), 200)
    assert len(cmp["ai_assessments"]) == 1 and cmp["manual_grade"] == 2
    assert db_session.get(Embryo, emb_id).grade == 2


def test_F6_1_dashboard_kpis_after_login(client, db_session, admin_org_id):
    """SDS F6-1 · SRS FR7.1: the dashboard returns its KPIs to a signed-in administrator."""
    assert _ok(client.get("/dashboard/kpis", headers=_h(client, db_session, admin_org_id, "admin")), 200)["kpis"]


def test_F6_2_and_I5_1_new_transfer_updates_counts(client, db_session, admin_org_id):
    """SDS F6-2 and I5-1 · SRS FR7.1: a new transfer adds one to the programme's transfer count."""
    admin = _h(client, db_session, admin_org_id, "admin")
    before = _ok(client.get("/dashboard/charts", headers=admin), 200)["kpis"]["total_transfers"]
    _transfer(client, db_session, admin_org_id)
    assert _ok(client.get("/dashboard/charts", headers=admin), 200)["kpis"]["total_transfers"] == before + 1


def test_F6_3_and_I5_2_pregnancy_outcome_updates_statistics(client, db_session, admin_org_id):
    """SDS F6-3 and I5-2 · SRS FR7.1: recording a pregnant first check adds one to the pregnant count."""
    admin = _h(client, db_session, admin_org_id, "admin")
    _lab, vet, _chain, tr = _transfer(client, db_session, admin_org_id)
    before = _ok(client.get("/dashboard/charts", headers=admin), 200)["kpis"]["pregnant"]
    _ok(_pc(client, vet, tr["transfer_id"], "Pregnant"), 201)
    assert _ok(client.get("/dashboard/charts", headers=admin), 200)["kpis"]["pregnant"] == before + 1


def test_F6_4_dashboard_content_by_role(client, db_session, admin_org_id):
    """SDS F6-4 · SRS FR7.11: each role gets its own dashboard, enforced by the server."""
    researcher = _h(client, db_session, admin_org_id, "researcher")
    lab, vet = _lab_and_vet(client, db_session, admin_org_id)
    assert client.get("/dashboard/operations", headers=researcher).status_code == 403
    assert client.get("/dashboard/operations", headers=lab).status_code == 200
    assert client.get("/dashboard/performance?dimension=protocol", headers=lab).status_code == 403
    assert client.get("/dashboard/charts", headers=vet).status_code == 403


def test_F7_1_create_et_record(client, db_session, admin_org_id):
    """SDS F7-1 · SRS FR4.3: a valid embryo and recipient create a transfer record."""
    _lab, _vet, chain, tr = _transfer(client, db_session, admin_org_id)
    assert tr["embryo_id"] == chain["embryo"]["embryo_id"]


def test_F7_2_et_without_recipient_rejected(client, db_session, admin_org_id):
    """SDS F7-2 · SRS FR4.3 (BR4.3): a transfer without a recipient is refused."""
    lab, vet = _lab_and_vet(client, db_session, admin_org_id)
    chain = _full_chain(client, lab)
    assert _et(client, vet, chain["embryo"]["embryo_id"], None).status_code == 422


def test_F7_3_reuse_transferred_embryo_blocked(client, db_session, admin_org_id):
    """SDS F7-3 · SRS FR4.2: an embryo already in a transfer cannot be transferred again."""
    _lab, vet, chain, _tr = _transfer(client, db_session, admin_org_id)
    assert _et(client, vet, chain["embryo"]["embryo_id"], _recipient(client, vet)["recipient_id"]).status_code == 409


def test_F7_4_pc1_pregnant_updates_et(client, db_session, admin_org_id):
    """SDS F7-4 · SRS FR4.4: a first check of Pregnant is recorded on the transfer."""
    _lab, vet, _chain, tr = _transfer(client, db_session, admin_org_id)
    _ok(_pc(client, vet, tr["transfer_id"], "Pregnant"), 201)
    db_session.expire_all()
    assert db_session.get(ETTransfer, tr["transfer_id"]).pc1_result == "Pregnant"


def test_F7_5_recheck_keeps_et_pending(client, db_session, admin_org_id):
    """SDS F7-5 · SRS FR4.4: a first check of Recheck leaves the transfer without a result."""
    _lab, vet, _chain, tr = _transfer(client, db_session, admin_org_id)
    _ok(_pc(client, vet, tr["transfer_id"], "Recheck"), 201)
    db_session.expire_all()
    assert db_session.get(ETTransfer, tr["transfer_id"]).pc1_result == "Recheck"


# ══════════════════════════════════════════════════════════════════════════
# 5.3 Business rules
# ══════════════════════════════════════════════════════════════════════════

def test_BR01_unauthenticated_access_rejected(client):
    """SDS BR-01 · SRS SEC-1: a protected endpoint refuses a request without a session."""
    assert client.get("/analytics/kpis").status_code == 401


def test_BR02_admin_opens_user_management(client, db_session, admin_org_id):
    """SDS BR-02 · SRS FR1.2: an administrator opens user management."""
    assert client.get("/admin/users", headers=_h(client, db_session, admin_org_id, "admin")).status_code == 200


def test_BR03_embryologist_records_opu_then_ivm(client, db_session, admin_org_id):
    """SDS BR-03 · SRS FR3.1, FR3.2: an OPU session is recorded (by the veterinarian since DEC-178) and then the embryologist records its IVM batch."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    opu = _opu(client, h, _donor(client, h)["donor_id"])
    assert _ivm(client, h, opu["opu_id"])["ivm_batch_id"]


def test_BR04_ivf_without_ivm_blocked(client, db_session, admin_org_id):
    """SDS BR-04 · SRS FR3.5 (BR3.5): IVF without IVM is refused with a reason."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    opu = _opu(client, h, _donor(client, h)["donor_id"])
    r = _ivf(client, h, opu["opu_id"])
    assert r.status_code == 422 and "IVM" in r.json()["detail"]


def test_BR05_invalid_prediction_value_gives_no_prediction(client, db_session, admin_org_id):
    """SDS BR-05 · SRS FR5.1, DR-1: a CL of 999 mm is refused and no prediction is stored."""
    h = _h(client, db_session, admin_org_id, "veterinarian")
    before = db_session.query(Prediction).count()
    assert client.post("/predict/pregnancy", headers=h, json={"cl_measure_mm": 999, "embryo_stage": 7}).status_code == 422
    assert db_session.query(Prediction).count() == before


def test_BR06_invalid_embryo_image_blocks_grading(client, db_session, admin_org_id):
    """SDS BR-06 · SRS FR6.2: an upload that is not an image is refused and nothing is saved."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    emb_id = _full_chain(client, h)["embryo"]["embryo_id"]
    r = _grade_or_skip(client, h, emb_id, "bad.jpg", b"not an image at all", "image/jpeg")
    assert r.status_code in (400, 415, 422)
    assert _ok(client.get(f"/grade/embryo/{emb_id}/assessments", headers=h), 200)["ai_assessments"] == []


def test_BR07_transferred_embryo_blocked_for_et(client, db_session, admin_org_id):
    """SDS BR-07 · SRS FR4.2: a veterinarian cannot choose an embryo already transferred."""
    _lab, vet, chain, _tr = _transfer(client, db_session, admin_org_id)
    assert _et(client, vet, chain["embryo"]["embryo_id"], _recipient(client, vet)["recipient_id"]).status_code == 409


def test_BR08_valid_pc1_outcome_updates_et(client, db_session, admin_org_id):
    """SDS BR-08 · SRS FR4.4: a first check of Open (not pregnant) is recorded on the transfer."""
    _lab, vet, _chain, tr = _transfer(client, db_session, admin_org_id)
    _ok(_pc(client, vet, tr["transfer_id"], "Open"), 201)
    db_session.expire_all()
    assert db_session.get(ETTransfer, tr["transfer_id"]).pc1_result == "Open"


# ══════════════════════════════════════════════════════════════════════════
# 5.4 Integration testing
# ══════════════════════════════════════════════════════════════════════════

def test_I1_1_opu_linked_to_donor(client, db_session, admin_org_id):
    """SDS I1-1 · SRS FR3.1: an OPU session read back is linked to its donor."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    donor = _donor(client, h)
    opu = _opu(client, h, donor["donor_id"])
    assert _ok(client.get(f"/opu-sessions/{opu['opu_id']}", headers=h), 200)["donor_id"] == donor["donor_id"]


def test_I1_2_opu_ivm_ivf_each_linked(client, db_session, admin_org_id):
    """SDS I1-2 · SRS FR3.3, FR3.5: OPU -> IVM -> IVF, each linked to the one before."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    chain = _full_chain(client, h)
    ivf = _ok(client.get(f"/ivf-batches/{chain['ivf']['ivf_batch_id']}", headers=h), 200)
    assert (ivf["opu_id"], ivf["ivm_batch_id"]) == (chain["opu"]["opu_id"], chain["ivm"]["ivm_batch_id"])


def test_I1_3_embryo_traceable_to_donor_sire_and_ivf(client, db_session, admin_org_id):
    """SDS I1-3 · SRS FR3.4, FR3.5: from an embryo, its IVF batch, OPU session, donor and sire are reachable."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    chain = _full_chain(client, h)
    emb = _ok(client.get(f"/embryos/{chain['embryo']['embryo_id']}", headers=h), 200)
    assert emb["opu_id"] == chain["opu"]["opu_id"], "an IVF batch given without a session takes the batch's session"
    ivf = _ok(client.get(f"/ivf-batches/{emb['ivf_batch_id']}", headers=h), 200)
    opu = _ok(client.get(f"/opu-sessions/{ivf['opu_id']}", headers=h), 200)
    assert opu["donor_id"] == chain["donor"]["donor_id"] and ivf["sire_id"] == chain["sire"]["sire_id"]


def test_I2_1_lab_embryo_loads_in_grading(client, db_session, admin_org_id):
    """SDS I2-1 · SRS FR6.5: an embryo the lab recorded can be opened for grading."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    emb_id = _full_chain(client, h)["embryo"]["embryo_id"]
    assert _ok(client.get(f"/grade/embryo/{emb_id}/assessments", headers=h), 200)["ai_assessments"] == []


def test_I2_2_grading_result_linked_to_same_embryo(client, db_session, admin_org_id):
    """SDS I2-2 · SRS FR6.5: the grading result is recorded against the same embryo."""
    h = _h(client, db_session, admin_org_id, "embryologist")
    emb_id = _full_chain(client, h)["embryo"]["embryo_id"]
    _ok(_grade_or_skip(client, h, emb_id, "blq1.jpg", _image_or_skip(), "image/jpeg"), 200)
    cmp = _ok(client.get(f"/grade/embryo/{emb_id}/assessments", headers=h), 200)
    assert cmp["ai_assessments"] and all(a["embryo_id"] == emb_id for a in cmp["ai_assessments"])


def test_I3_1_available_embryo_and_recipient_create_et(client, db_session, admin_org_id):
    """SDS I3-1 · SRS FR4.2, FR4.3: a lab embryo and a recipient make a transfer."""
    lab, vet = _lab_and_vet(client, db_session, admin_org_id)
    chain = _full_chain(client, lab)
    rcp = _recipient(client, vet)
    assert _ok(_et(client, vet, chain["embryo"]["embryo_id"], rcp["recipient_id"]), 201)["recipient_id"] == rcp["recipient_id"]


def test_I3_2_case_history_shows_production_and_et(client, db_session, admin_org_id):
    """SDS I3-2 · SRS FR2.5, FR2.10: the case shows the embryo's production and the transfer, in one timeline."""
    lab, _vet, _chain, tr = _transfer(client, db_session, admin_org_id)
    case = _ok(client.get(f"/cases/{tr['transfer_id']}", headers=lab), 200)
    assert case["embryo_stage"] == 7 and case["donor"] is not None
    timeline = _ok(client.get(f"/case-timeline/{tr['transfer_id']}/timeline", headers=lab), 200)
    assert [e["kind"] for e in timeline["events"]] == ["opu", "ivm", "ivf", "transfer"]


def test_I4_1_prediction_linked_to_transfer(client, db_session, admin_org_id):
    """SDS I4-1 · SRS FR5.5: a prediction asked for a transfer is stored against that transfer."""
    _lab, vet, _chain, tr = _transfer(client, db_session, admin_org_id)
    body = _ok(_predict_or_skip(client, vet, **FULL_ET, transfer_id=tr["transfer_id"]), 200)
    row = db_session.query(Prediction).filter(Prediction.request_id == body["request_id"]).first()
    assert row is not None and row.transfer_id == tr["transfer_id"]


def test_I4_2_prediction_shown_on_case(client, db_session, admin_org_id):
    """SDS I4-2 · SRS FR2.10: the case shows the prediction made for its transfer."""
    lab, vet, _chain, tr = _transfer(client, db_session, admin_org_id)
    _ok(_predict_or_skip(client, vet, **FULL_ET, transfer_id=tr["transfer_id"]), 200)
    assert _ok(client.get(f"/cases/{tr['transfer_id']}", headers=lab), 200)["pregnancy_prediction"] is not None


def test_I5_3_refresh_shows_latest_values(client, db_session, admin_org_id):
    """SDS I5-3 · SRS FR7.1: reading the dashboard twice with nothing changed gives the same figures."""
    admin = _h(client, db_session, admin_org_id, "admin")
    assert _ok(client.get("/dashboard/charts", headers=admin), 200)["kpis"] == \
        _ok(client.get("/dashboard/charts", headers=admin), 200)["kpis"]


def _change_role_then_sign_in(client, db, org, new_role):
    admin = _h(client, db, org, "admin")
    target = _mkuser(db, org, "researcher")
    uid = db.query(User).filter(User.username == target).one().user_id
    _ok(client.put(f"/admin/users/{uid}", headers=admin, json={"role": new_role}), 200)
    return admin, {"Authorization": f"Bearer {_ok(_sign_in(client, target), 200)['access_token']}"}


def test_I6_1_embryologist_role_grants_lab_access(client, db_session, admin_org_id):
    """SDS I6-1 · SRS FR1.20: once an administrator makes a user an embryologist, lab writes are allowed (the OPU is the
    veterinarian's since DEC-178, so the IVM that follows it)."""
    admin, h = _change_role_then_sign_in(client, db_session, admin_org_id, "embryologist")
    donor = _donor(client, admin)
    opu = _ok(client.post("/opu-sessions/", headers=admin, json={"donor_id": donor["donor_id"], "opu_date": TODAY}), 201)
    assert client.post(f"/lab/opu-sessions/{opu['opu_id']}/ivm-batches", headers=h, json={"ivm_date": TODAY}).status_code in (200, 201)


def test_I6_2_veterinarian_role_grants_et_access(client, db_session, admin_org_id):
    """SDS I6-2 · SRS FR1.20: once an administrator makes a user a veterinarian, recipient writes are allowed."""
    _admin, h = _change_role_then_sign_in(client, db_session, admin_org_id, "veterinarian")
    assert client.post("/recipients/", headers=h, json={"tag_id": _tag("RCP")}).status_code == 201


def test_I6_3_deactivated_user_loses_access(client, db_session, admin_org_id):
    """SDS I6-3 · SRS FR1.20: after deactivation, the existing session and a new sign-in are both refused."""
    admin = _h(client, db_session, admin_org_id, "admin")
    target = _mkuser(db_session, admin_org_id, "embryologist")
    old = _ok(_sign_in(client, target), 200)["access_token"]
    uid = db_session.query(User).filter(User.username == target).one().user_id
    assert client.delete(f"/admin/users/{uid}", headers=admin).status_code == 204
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {old}"}).status_code in (401, 403)
    assert _sign_in(client, target).status_code == 403
