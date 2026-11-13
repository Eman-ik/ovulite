"""Regression: "Non Pregnant" was saved as Pregnant.

The old loaders (since removed) tested for the substring "pregnant" before "open", so "Non Pregnant" and "Not pregnant" were stored
as Pregnant, turning a negative check into a pregnancy. The API reader matched whole words but did not know the
negative phrasings, so it dropped them from every rate instead.
"""
from datetime import date

import pytest
from pydantic import ValidationError

from app.api.transfers import _clean_pregnancy_result
from app.services.canonical_intake import CanonicalET
from app.services.pregnancy_results import normalize_pregnancy_result

NEGATIVE = ["Non Pregnant", "non pregnant", "Non-Pregnant", "NON PREGNANT", "Nonpregnant", "Not Pregnant",
            "not  pregnant", "Not-pregnant", "Open", " open ", "O", "Negative"]
POSITIVE = ["Pregnant", "pregnant ", "PREGNANT", "P", "Positive"]


@pytest.mark.parametrize("value", NEGATIVE)
def test_negative_results_are_open_everywhere(value):
    assert normalize_pregnancy_result(value) == "Open"
    assert _clean_pregnancy_result(value) == "Open"


@pytest.mark.parametrize("value", POSITIVE)
def test_positive_results_are_pregnant_everywhere(value):
    assert normalize_pregnancy_result(value) == "Pregnant"


def test_unrecognised_text_is_not_guessed():
    for value in ("Calved", "Abort 152 days", "Pregnant?", ""):
        assert normalize_pregnancy_result(value) is None
    assert normalize_pregnancy_result("Re-check") == "Recheck"


def test_csv_intake_reads_non_pregnant_as_open():
    base = {"et_number": 1, "et_date": date(2025, 6, 1), "recipient_tag": "R1", "farm_location": "Farm",
            "embryo_stage": 7, "embryo_grade": 1, "pc1_date": date(2025, 7, 1)}
    assert CanonicalET(**base, pc1_result="Non Pregnant").pc1_result == "Open"
    assert CanonicalET(**base, pc1_result="Not pregnant").pc1_result == "Open"
    with pytest.raises(ValidationError):
        CanonicalET(**base, pc1_result="Calved")
