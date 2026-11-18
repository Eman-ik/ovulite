"""Regression: why an estimate is "lower reliability", in people's words (SRS FR5.7, AIG-6; demo critical path step 16).

The screen showed the model's column names: "bc_missing is outside the training reference range", "Unseen
donor_breed category: Crossbred". And it said "no body condition score entered" for a case that had one: the
indicator was unusual because, in the training cases, a score was rarely recorded.
"""
import pytest

from ml.predict import _unusual_reason


@pytest.mark.parametrize("feature, features, said", [
    ("bc_missing", {}, "No body condition score entered, which was rare among the training cases"),
    ("bc_missing", {"bc_score": 3}, "A body condition score was entered, which was rare among the training cases"),
    ("donor_breed__Angus", {}, "Donor breed Angus was rare among the training cases"),
    ("cl_measure_mm", {"cl_measure_mm": 40.0}, "CL size 40 is outside the range of the training cases"),
    ("cl_measure_mm", {}, "CL size not entered: the value used in its place is outside the range of the training cases"),
    ("days_opu_to_et", {"days_opu_to_et": 12}, "Days from OPU to transfer 12 is outside the range of the training cases"),
])
def test_fr5_7_an_unusual_input_is_named_as_people_say_it(feature, features, said):
    assert _unusual_reason(feature, features) == said


def test_fr5_7_no_reason_shows_a_column_name():
    for feature in ("bc_missing", "bc_score", "cl_side__Unknown", "technician_name__Ruben", "sire_bw_epd"):
        assert "_" not in _unusual_reason(feature, {}), feature
