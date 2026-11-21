"""A stored record that breaks a rule written after it was saved (SRS FR2.49, REL-10; Phase 4b).

The record is listed, opened and counted as before; its answer names each rule it breaks (`data_issues`), and the
screens mark it "Needs review". The rules are those a new record of its kind must meet (its `*Base` schema), the same
ones the API refuses a new record for. Transfers have done this since PLAN 2.6 (`api/transfers.py`); OPU sessions and
IVF batches since Phase 4b. Embryos cannot be stored breaking theirs (the database's CHECKs hold the same rules).
"""
from __future__ import annotations

from pydantic import BaseModel, ValidationError


def broken_rules(model: type[BaseModel], values: dict) -> list[str]:
    """Each rule of `model` the stored `values` break, in words. A value not stored (None) takes the model's default,
    so a column that is merely empty is not called a broken rule unless the model requires it."""
    try:
        model.model_validate({k: v for k, v in values.items() if k in model.model_fields and v is not None})
    except ValidationError as error:
        return [item["msg"].removeprefix("Value error, ") for item in error.errors()]
    return []
