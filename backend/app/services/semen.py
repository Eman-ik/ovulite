"""Semen type and sorted sex (SRS DR-7; FR2.54, FR3.3, FR4.31; Phases 4c and 4d).

Semen is Conventional or Sexed; sexed semen is sorted to Female or Male, conventional semen is Not sorted. Kept on an
order line (migration 047), an IVF batch and an insemination (migration 047). Empty where nothing was recorded: none
of the imported order lines, IVF batches or inseminations says which sex its semen was sorted to.
"""
from __future__ import annotations

from typing import Literal, Optional

SortedSex = Literal["Female", "Male", "Not sorted"]
SORTED_SEXES = ("Female", "Male", "Not sorted")

# The database's own rules (a CASE, as a CHECK passes on NULL).
SQL_VALUES = "sorted_sex IS NULL OR sorted_sex IN ('Female', 'Male', 'Not sorted')"
SQL_MATCHES = ("CASE WHEN sorted_sex IN ('Female', 'Male') THEN semen_type = 'Sexed' "
               "WHEN sorted_sex = 'Not sorted' THEN semen_type = 'Conventional' ELSE true END")


def check(semen_type: Optional[str], sorted_sex: Optional[str]) -> None:
    """Raises ValueError (a 422 in a request model) when the sorted sex does not fit the semen type."""
    if sorted_sex in ("Female", "Male") and semen_type != "Sexed":
        raise ValueError(f"Semen sorted to {sorted_sex} is sexed semen: give its semen type as Sexed")
    if sorted_sex == "Not sorted" and semen_type != "Conventional":
        raise ValueError("Semen that is not sorted is conventional semen: give its semen type as Conventional")
