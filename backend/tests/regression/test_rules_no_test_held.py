"""Regression: the rules that broke in silence (25 November; docs/evidence/validation-2026-11-25/RESULTS.md).

50 rules were broken one at a time in a copy of the code and 7 made no test fail. One has its test in test_input_rules.py (a transfer
planned in the past); the other six are here. Each was then broken again, and its test fails.
"""
from datetime import date, timedelta
from types import SimpleNamespace

from app.models import ETTransfer, Prediction, Recipient
from app.models.insemination import InseminationCheck, InseminationCycle
from app.services import audit_chain
from app.services.model_verdict import AUC_CHANCE_CEILING, verdict
from app.services.recipient_availability import GESTATION_HOLD_DAYS, recipient_availability
from app.services.worklist import FIRST_CHECK_UNTIL
from ml.qc import detect
from ml.qc.config import Settings

from .test_vet_worklist import _transfer, _worklist

TODAY = date.today()


def test_fr4_35_a_cow_pregnant_from_an_insemination_is_held_to_her_300th_day(db_session, admin_org_id):
    cow = Recipient(organization_id=admin_org_id, tag_id="EDGE-300")
    db_session.add(cow)
    db_session.flush()
    served = TODAY - timedelta(days=GESTATION_HOLD_DAYS)
    cycle = InseminationCycle(organization_id=admin_org_id, recipient_id=cow.recipient_id, animal_tag=cow.tag_id, decision="Inseminated", insemination_date=served)
    db_session.add(cycle)
    db_session.flush()
    db_session.add(InseminationCheck(organization_id=admin_org_id, cycle_id=cycle.cycle_id, check_date=served + timedelta(days=40), result="Pregnant"))
    db_session.flush()
    held = lambda on: recipient_availability(db_session, cow.recipient_id, admin_org_id, on)[0]  # noqa: E731
    assert "recorded pregnant" in held(TODAY) and held(TODAY + timedelta(days=1)) is None


def test_fr4_22_a_first_check_is_overdue_after_its_last_day_not_on_it(client, auth_headers, db_session, admin_org_id):
    on, after = _transfer(db_session, admin_org_id, FIRST_CHECK_UNTIL), _transfer(db_session, admin_org_id, FIRST_CHECK_UNTIL + 1)
    state = {c["transfer_id"]: c["state"] for c in _worklist(client, auth_headers)["checks"]}
    assert (state[on.transfer_id], state[after.transfer_id]) == ("due", "overdue")


def test_fr5_20_only_a_used_estimate_counts(db_session, admin_org_id):
    t = ETTransfer(organization_id=admin_org_id, et_date=TODAY)
    db_session.add(t)
    db_session.flush()
    made = lambda **f: Prediction(organization_id=admin_org_id, transfer_id=t.transfer_id, model_name="m", probability=0.5, is_retrospective=f.pop("late", False), selected_for_case=f.pop("used", False), **f)  # noqa: E731
    assert [p.counts_in_monitoring for p in (made(), made(late=True), made(used=True), made(used=True, actual_outcome="Open"))] == [False, False, True, True]


def test_aig_8_a_model_exactly_at_the_chance_line_is_not_under_it():
    says = lambda auc: verdict({"best_model": "m", "models": {"m": {"holdout_metrics": {"roc_auc": auc}}}})["experimental"]  # noqa: E731
    assert says(AUC_CHANCE_CEILING - 0.001) is True and says(AUC_CHANCE_CEILING) is False


def test_fr8_3_one_method_alone_is_a_warning_and_two_are_critical():
    o = detect.Observation(group="g", entity_type=detect.PROGRAMME, entity_id="p", entity="p", metric="cleavage", period="2026-01", value=0.2, n=60, cases=60, low=0.4, high=0.8, centre=0.6)
    severity = lambda *methods: detect._alert((detect.PROGRAMME, "p", "cleavage", "2026-01"), detect._Finding(o, signals={m: "seen" for m in methods}), Settings(), None)["severity"]  # noqa: E731
    assert severity(detect.CHART) == "warning" and severity(detect.CHART, detect.ROBUST_Z) == "critical"


def test_fr10_4_a_changed_or_missing_audit_entry_is_found():
    """The chain is PostgreSQL's (the suite runs on SQLite), so the rows its query returns are given; it is intact until one is changed."""
    entry = lambda n, recomputed=None, seq=None, prev=None: SimpleNamespace(chain_seq=n, audit_id=n, entry_hash=f"h{n}", recomputed=recomputed or f"h{n}",  # noqa: E731
                                                                            previous_seq=(n - 1 if seq is None else seq) if n > 1 else None, prev_hash=f"h{n - 1}", previous_entry=prev or f"h{n - 1}")

    class Db:
        def __init__(self, rows):
            self.rows, self.calls = rows, 0

        def get_bind(self):
            return SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))

        def execute(self, _sql):
            self.calls += 1
            return SimpleNamespace(all=lambda: self.rows, scalar_one=lambda: 0)

    assert audit_chain.verify(Db([entry(1), entry(2), entry(3)]))["intact"] is True
    changed = audit_chain.verify(Db([entry(1), entry(2, recomputed="other"), entry(3)]))
    assert changed["intact"] is False and changed["first_problems"][0]["problem"] == "The entry was changed after it was written"
    missing = audit_chain.verify(Db([entry(1), entry(3, seq=1)]))
    assert missing["intact"] is False and "missing or was replaced" in missing["first_problems"][0]["problem"]


def test_fr2_18_a_dot_is_an_empty_cell_in_the_screens_import():
    """Found by the report's cases: the older importer read it as empty, the screen's as text."""
    from app.services.canonical_intake import clean_value

    assert [clean_value(field, ".") for field in ("cl_measure_mm", "recipient_tag", "pc1_date", "embryo_stage")] == [(None, None)] * 4


def test_fr4_13_a_refused_date_order_names_both_dates(client, auth_headers):
    """Found by the report's cases: four refusals named one date, or none."""
    from datetime import date, timedelta

    from tests.et_numbers import next_et_number

    day = lambda n: str(date.today() + timedelta(days=n))  # noqa: E731
    cow = client.post("/recipients/", headers=auth_headers, json={"tag_id": f"DATES-{next_et_number()}"}).json()["recipient_id"]
    transfer = client.post("/transfers/", headers=auth_headers, json={"et_number": next_et_number(), "et_date": day(-40), "recipient_id": cow}).json()["transfer_id"]
    check = client.post(f"/vet/transfers/{transfer}/pregnancy-checks", headers=auth_headers, json={"check_date": day(-41), "result": "Open", "method": "Ultrasound"})
    calving = client.post(f"/vet/transfers/{transfer}/calving", headers=auth_headers, json={"outcome": "Live Birth", "calving_date": day(-42)})
    for refused, first in ((check, day(-41)), (calving, day(-42))):
        assert refused.status_code == 422 and first in refused.text and day(-40) in refused.text, refused.text
