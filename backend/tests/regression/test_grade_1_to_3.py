"""Regression: embryo quality is graded 1 to 3, and a degenerated embryo is discarded with no grade (SRS FR3.4, DR-3; migration 059, DEC-155)."""
import re
from pathlib import Path

import pytest
from sqlalchemy import CheckConstraint

import app.models  # noqa: F401  (registers every table)
from app.database import Base

ROOT = Path(__file__).resolve().parents[3]


def test_dr_3_the_database_takes_no_grade_above_3():
    rules = {c.name: str(c.sqltext) for t in Base.metadata.sorted_tables for c in t.constraints if isinstance(c, CheckConstraint) and c.name
             and re.search(r"grade", c.name) and "BETWEEN" in str(c.sqltext)}
    assert {"ck_embryos_grade", "ck_embryo_observations_grade", "ck_embryo_thaws_grade", "ck_embryo_ai_grade_range"} <= set(rules)
    assert all(re.search(r"BETWEEN 1 AND 3", sql) for sql in rules.values()), rules
    migration = (ROOT / "backend/alembic/versions/059_grade_1_to_3.py").read_text(encoding="utf-8")
    assert "_limits(3)" in migration and "Upgrade refused" in migration


@pytest.mark.parametrize("grade, code", [(1, 201), (2, 201), (3, 201), (4, 422), (0, 422)])
def test_fr3_4_an_embryo_is_graded_1_to_3(client, auth_headers, grade, code):
    made = client.post("/embryos/", headers=auth_headers, json={"origin": "Brought in", "stage": 7, "grade": grade, "fresh_or_frozen": "Fresh", "status": "In Culture"})
    assert made.status_code == code, made.text


def test_fr3_4_a_degenerated_embryo_is_discarded_with_its_reason_and_no_grade(client, auth_headers):
    made = client.post("/embryos/", headers=auth_headers, json={"origin": "Brought in", "stage": 7, "fresh_or_frozen": "Fresh", "status": "Discarded", "discarded_reason": "Degenerated"})
    assert made.status_code == 201, made.text
    assert (made.json()["grade"], made.json()["status"], made.json()["discarded_reason"]) == (None, "Discarded", "Degenerated")


def test_no_screen_or_answer_offers_a_fourth_grade():
    for folder, kinds in (("frontend/src", ("*.ts", "*.tsx")), ("backend/app", ("*.py",))):
        for kind in kinds:
            for path in (ROOT / folder).rglob(kind):
                text = path.read_text(encoding="utf-8")
                found = re.search(r"grade[ -]4\b|[Gg]rades? 1(?: to |–|-)4|IETS (?:quality )?grade 1–4", text)
                assert not found, (path.name, found.group(0))
