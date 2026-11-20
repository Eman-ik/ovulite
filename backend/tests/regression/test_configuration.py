"""SRS MAINT-8 (Phase 1 step 24, migration 041): every configurable value listed, and every change to one audited.

The list is SRS Appendix F, value for value: a value added to one and not the other fails here. Each value is read
from the constant or setting the code uses, so the list cannot drift from the code. When the application starts with
a value different from the last record, the change is kept (before, after, the release). Before: the values lived in
the code and the environment, and nothing listed them or recorded a change.
"""
import re
from pathlib import Path

from app.api import auth
from app.services import configuration, field_rules, lab_timing, outsider_results
from app.version import VERSION

REPO = Path(__file__).resolve().parents[3]


def _appendix_f_labels() -> list[str]:
    srs = (REPO / "docs" / "SRS.md").read_text(encoding="utf-8")
    part = srs[srs.index("## Appendix F"):srs.index("## Appendix G")]
    return [line.strip("|").split("|")[0].strip() for line in part.splitlines()
            if line.startswith("| ") and not line.startswith("| Parameter")]


def test_maint_8_every_value_of_appendix_f_is_listed_and_nothing_else():
    listed = [s.label for s in configuration.SETTINGS]
    assert sorted(listed) == sorted(_appendix_f_labels())
    assert len(set(listed)) == len(listed)
    assert all(s.changed_by in (configuration.RELEASE, configuration.DEPLOYMENT, configuration.NOT_USED)
               for s in configuration.SETTINGS)


def test_maint_8_each_value_is_the_one_the_code_uses():
    values = configuration.current()
    assert values["Failed sign-ins before lockout"] == auth.LOCKOUT_ATTEMPTS == 5
    assert values["Stale embryo reservation after"] == field_rules.STALE_AFTER_DAYS
    assert values["A frozen embryo transferred too soon, flagged"] == lab_timing.FROZEN_MIN_DAYS_AFTER_OPU
    assert values["Usual IVM duration; outside it is flagged"] == [18, 30]
    assert values["Outsider suppression threshold"] == outsider_results.MIN_GROUP
    assert values["Likelihood-band thresholds"] == [0.35, 0.65]  # not the 30/60 the SRS proposes (OI-7)
    used = [s.label for s in configuration.SETTINGS if s.changed_by != configuration.NOT_USED]
    unread = [label for label in used if values.get(label) is None and label != "Grading low-confidence threshold"]
    assert unread == [], unread  # the grader's line is empty only where no grader is installed
    # The group-rate minimum lives in the frontend: this copy must be its value.
    table = (REPO / "frontend" / "src" / "components" / "common" / "GroupRateTable.tsx").read_text(encoding="utf-8")
    assert int(re.search(r"SMALL_SAMPLE = (\d+)", table).group(1)) == values["Technician comparison minimum"]


def test_maint_8_a_change_is_recorded_the_first_time_the_application_runs_with_it(db_session, monkeypatch):
    configuration.record_at_start(db_session)  # the values as they stand now are recorded (or already were)
    assert configuration.record_at_start(db_session) is None  # unchanged: nothing new is kept
    monkeypatch.setattr(field_rules, "STALE_AFTER_DAYS", 3)
    recorded = configuration.record_at_start(db_session)
    assert recorded["release"] == VERSION and not recorded["first"]
    assert recorded["changed"] == [{"label": "Stale embryo reservation after", "before": 2, "after": 3}]
    kept = configuration.changes(db_session)[0]
    assert (kept["changed"], kept["release"]) == (recorded["changed"], VERSION)  # as stored, with its release


def test_maint_8_the_administrator_reads_the_list_and_its_changes(client, auth_headers, db_session):
    configuration.record_at_start(db_session)  # what the application's start does (checked live in tests/e2e)
    answer = client.get("/admin/configuration", headers=auth_headers)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert len(body["values"]) == len(configuration.SETTINGS)
    lockout = next(v for v in body["values"] if v["label"] == "Lockout period")
    assert (lockout["value"], lockout["changed_by"]) == (15, configuration.DEPLOYMENT)
    assert body["changes"], "the start of the application keeps a record"
