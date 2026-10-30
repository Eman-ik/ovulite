"""Regression: "Non Pregnant" was saved as Pregnant.

The loaders tested for the substring "pregnant" before "open", so "Non Pregnant" and "Not pregnant" were stored
as Pregnant, turning a negative check into a pregnancy. The API reader matched whole words but did not know the
negative phrasings, so it dropped them from every rate instead.
"""
import csv
import importlib.util
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.api.transfers import _clean_pregnancy_result
from app.models import ETTransfer, Organization
from app.services.canonical_intake import CanonicalET
from app.services.pregnancy_results import normalize_pregnancy_result
from scripts.ingest_et_data import COL, ingest_et_data, normalize_pc_result

REPO = Path(__file__).resolve().parents[3]
ET_DATA = REPO / "docs" / "dataset" / "ET Summary - ET Data.csv"

NEGATIVE = ["Non Pregnant", "non pregnant", "Non-Pregnant", "NON PREGNANT", "Nonpregnant", "Not Pregnant",
            "not  pregnant", "Not-pregnant", "Open", " open ", "O", "Negative"]
POSITIVE = ["Pregnant", "pregnant ", "PREGNANT", "P", "Positive"]


def load_root_loader():
    spec = importlib.util.spec_from_file_location("load_all_data", REPO / "load_all_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("value", NEGATIVE)
def test_negative_results_are_open_everywhere(value):
    assert normalize_pregnancy_result(value) == "Open"
    assert _clean_pregnancy_result(value) == "Open"
    assert normalize_pc_result(value) == "Open"
    assert load_root_loader().normalize_pc_result(value) == "Open"


@pytest.mark.parametrize("value", POSITIVE)
def test_positive_results_are_pregnant_everywhere(value):
    assert normalize_pregnancy_result(value) == "Pregnant"
    assert normalize_pc_result(value) == "Pregnant"


def test_unrecognised_text_is_not_guessed():
    for value in ("Calved", "Abort 152 days", "Pregnant?", ""):
        assert normalize_pregnancy_result(value) is None
    # The loader keeps what was written rather than inventing a result.
    assert normalize_pc_result("Calved") == "Calved"
    assert normalize_pregnancy_result("Re-check") == "Recheck"


def test_csv_intake_reads_non_pregnant_as_open():
    base = {"et_number": 1, "et_date": date(2025, 6, 1), "recipient_tag": "R1", "farm_location": "Farm",
            "embryo_stage": 7, "embryo_grade": 1, "pc1_date": date(2025, 7, 1)}
    assert CanonicalET(**base, pc1_result="Non Pregnant").pc1_result == "Open"
    assert CanonicalET(**base, pc1_result="Not pregnant").pc1_result == "Open"
    with pytest.raises(ValidationError):
        CanonicalET(**base, pc1_result="Calved")


@pytest.mark.skipif(not ET_DATA.exists(), reason="legacy ET Data export is not present")
def test_ingest_stores_non_pregnant_as_open(db_session, tmp_path):
    with ET_DATA.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    header = next(i for i, row in enumerate(rows) if row and row[COL["et_number"]].strip().lower() == "# et")
    row = list(next(r for r in rows[header + 1:] if r and r[COL["et_number"]].strip()))
    row[COL["pc1_result"]] = "Non Pregnant"
    row[COL["pc2_date"]] = ""
    row[COL["pc2_result"]] = "Not pregnant"
    path = tmp_path / "et.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows([rows[header], row])

    org = Organization(name="Ingest regression", slug="ingest-regression")
    db_session.add(org)
    db_session.flush()
    stats = ingest_et_data(str(path), db_session, organization_id=org.organization_id, commit=False)
    assert stats["rows_ingested"] == 1, stats
    db_session.flush()
    transfer = db_session.query(ETTransfer).filter_by(organization_id=org.organization_id).one()
    assert transfer.pc1_result == "Open"
    assert transfer.pc2_result == "Open"
