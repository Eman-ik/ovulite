"""Phase 7a: field and pregnancy checks (SRS FR4.16, FR4.17, FR4.22, FR4.25, FR4.26; migration 049, DEC-138).

The warnings are worked out from what is recorded and never refuse a save (`app/services/field_checks.py`); the
refusals are the no-CL override (FR4.17 with FR4.18), fetal sex only on a Pregnant result (FR4.25) and a second calf
only with twins (FR4.26).
"""
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from tests.et_numbers import next_et_number

DAY = date(2026, 3, 10)


def _case(**fields):
    batch = SimpleNamespace(ivf_date=fields.pop("ivf_date", None), sorted_sex=fields.pop("sorted_sex", None))
    embryo = SimpleNamespace(ivf_batch=batch, freezing_date=fields.pop("freezing_date", None))
    base = dict(et_date=DAY, heat_day=None, estrus_date=None, transfer_side=None, cl_side=None, pc1_date=None,
                fetal_sexing=None, embryo=embryo)
    return SimpleNamespace(**{**base, **fields})


def test_fr4_16_synchrony_compares_the_embryos_age_with_the_recipients_day():
    from app.services.configuration import SETTINGS
    from app.services.field_checks import SYNCHRONY_MARGIN_DAYS, transfer_warnings
    assert SYNCHRONY_MARGIN_DAYS == 1
    assert [s.read() for s in SETTINGS if s.label == "Synchrony margin"] == [1]  # Appendix F, read from the code
    assert transfer_warnings(_case(ivf_date=DAY - timedelta(days=7), heat_day=7)) == []
    assert transfer_warnings(_case(ivf_date=DAY - timedelta(days=7), heat_day=6)) == []  # within the margin
    far = transfer_warnings(_case(ivf_date=DAY - timedelta(days=7), heat_day=5))
    assert len(far) == 1 and "embryo is day 7 and the recipient day 5" in far[0]
    # A frozen embryo's age stops at its freezing; the recipient's day may come from her observed estrus.
    frozen = _case(ivf_date=date(2025, 1, 1), freezing_date=date(2025, 1, 8), estrus_date=DAY - timedelta(days=7))
    assert transfer_warnings(frozen) == []
    assert transfer_warnings(_case(heat_day=3)) == []  # no IVF date recorded: nothing said


def test_fr4_17_fr4_22_fr4_25_warn_on_the_side_the_first_check_and_the_fetal_sex():
    from app.services.field_checks import transfer_warnings
    assert any("CL is on the right" in w for w in transfer_warnings(_case(transfer_side="Left", cl_side="Right")))
    assert transfer_warnings(_case(transfer_side="Left", cl_side="Left")) == []
    assert any("20 days after" in w for w in transfer_warnings(_case(pc1_date=DAY + timedelta(days=20))))
    assert any("61 days after" in w for w in transfer_warnings(_case(pc1_date=DAY + timedelta(days=61))))
    assert transfer_warnings(_case(pc1_date=DAY + timedelta(days=25))) == []
    assert transfer_warnings(_case(pc1_date=DAY + timedelta(days=60))) == []
    assert any("sorted to Female" in w for w in transfer_warnings(_case(fetal_sexing="Male", sorted_sex="Female")))
    assert transfer_warnings(_case(fetal_sexing="Female", sorted_sex="Female")) == []
    assert transfer_warnings(_case(fetal_sexing="Not determined", sorted_sex="Female")) == []


def _new(client, h, expected=201, params=None, **fields):
    cow = client.post("/recipients/", headers=h, json={"tag_id": f"P7-{next_et_number()}"}).json()
    body = {"et_number": next_et_number(), "et_date": (date.today() - timedelta(days=70)).isoformat(),
            "recipient_id": cow["recipient_id"], **fields}
    made = client.post("/transfers/", headers=h, json=body, params=params or {})
    assert made.status_code == expected, made.text
    return made.json()


def test_fr4_17_a_recipient_with_no_cl_needs_a_reason_and_the_side_is_warned(client, auth_headers):
    h = auth_headers
    refused = _new(client, h, expected=422, cl_measure_mm=0)
    assert refused["detail"]["code"] == "eligibility_override_required"
    kept = _new(client, h, params={"override_reason": "Owner asked to go ahead"}, cl_measure_mm=0)
    assert kept["eligibility_override_reason"] == "Owner asked to go ahead"
    sided = _new(client, h, cl_measure_mm=14, cl_side="Right", transfer_side="Left")
    assert any("FR4.17" in w for w in sided["field_warnings"])  # the answer to the save
    read = client.get(f"/transfers/{sided['transfer_id']}", headers=h).json()
    assert any("FR4.17" in w for w in read["field_warnings"])  # and every read
    # An edit that sets the CL to none asks for the reason too; one that leaves it alone does not.
    plain = _new(client, h, cl_measure_mm=12)
    edit = client.put(f"/transfers/{plain['transfer_id']}", headers=h, json={"cl_measure_mm": 0},
                      params={"version": plain["version"]})
    assert edit.status_code == 422 and edit.json()["detail"]["code"] == "eligibility_override_required", edit.text
    notes = client.put(f"/transfers/{kept['transfer_id']}", headers=h, json={"notes": "seen"},
                       params={"version": kept["version"]})
    assert notes.status_code == 200, notes.text


def test_fr4_25_fetal_sex_only_on_a_pregnant_result(client, auth_headers):
    h = auth_headers
    when = (date.today() - timedelta(days=30)).isoformat()
    _new(client, h, expected=422, pc1_date=when, pc1_result="Open", fetal_sexing="Female")
    _new(client, h, expected=422, pc1_date=when, pc1_result="Pregnant", fetal_sexing="Heifer")
    made = _new(client, h, pc1_date=when, pc1_result="Pregnant", fetal_sexing="Female")
    assert made["fetal_sexing"] == "Female"
    gone = client.put(f"/transfers/{made['transfer_id']}", headers=h, json={"pc1_result": "Open"},
                      params={"version": made["version"], "reason": "re-read the scan"})
    assert gone.status_code == 422, gone.text  # the result cannot leave Pregnant while a fetal sex is recorded


def test_fr4_26_twins_at_calving(client, auth_headers, db_session):
    h = auth_headers
    when = (date.today() - timedelta(days=300)).isoformat()

    def pregnant():
        return _new(client, h, et_date=when, pc1_date=(date.today() - timedelta(days=270)).isoformat(),
                    pc1_result="Pregnant")

    def calve(t, expected=201, **fields):
        body = {"outcome": "Live Birth", "calving_date": (date.today() - timedelta(days=20)).isoformat(), **fields}
        made = client.post(f"/vet/transfers/{t['transfer_id']}/calving", headers=h, json=body)
        assert made.status_code == expected, made.text
        return made.json()

    calve(pregnant(), expected=422, calf_count=1, second_calf_sex="Male")
    calve(pregnant(), expected=422, outcome="Abortion", calf_count=1)
    twins = calve(pregnant(), calf_count=2, calf_sex="Female", calf_weight_kg="31.5", assisted=True,
                  second_calf_sex="Male", second_calf_outcome="Stillbirth", second_calf_weight_kg="28")
    assert (twins["calf_count"], twins["second_calf_sex"], twins["second_calf_outcome"]) == (2, "Male", "Stillbirth")
    # An edit back to a single calf with the second calf still recorded is refused, as a new record would be.
    single = client.patch(f"/vet/calving/{twins['calving_id']}", headers=h, json={"calf_count": 1},
                          params={"version": twins["version"]})
    assert single.status_code == 422, single.text
    # The database keeps the rule whatever writes the row.
    from app.models.calving_record import CalvingRecord
    row = db_session.get(CalvingRecord, twins["calving_id"])
    savepoint = db_session.begin_nested()
    row.calf_count = 1
    with pytest.raises(IntegrityError):
        db_session.flush()
    savepoint.rollback()
