"""Updates are checked like creations (SRS SEC-14, PLAN step 2.6).

An update used to be applied field by field with no rule at all: a donor's tag could be set to nothing, a check's
date moved to the future, a count made negative, all things a new record is refused for. Now the record as it would
stand after the update is checked against the rules of a new record (its Create schema). The update is refused (422,
in the same form as a refused creation) when a value it sets breaks a rule, or when it makes the record break a rule
across fields that it did not break before.

Problems a record already had in fields the update leaves alone are not blamed on the edit, so older records stay
editable: an imported record that breaks a rule written later (a value a new record must have) can still have its
other fields corrected. Fixing the problem itself is of course allowed.
"""
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ValidationError


def _problems(model: type[BaseModel], values: dict) -> dict[tuple, dict]:
    """The rule violations of `values` under `model`, keyed by where and what (location, type, message)."""
    try:
        model.model_validate(values)
    except ValidationError as error:
        return {(tuple(e["loc"]), e["type"], e["msg"]): e for e in error.errors()}
    return {}


def checked_changes(record, payload: BaseModel, create_model: type[BaseModel]) -> dict:
    """The fields the payload sets, after refusing them if they break a rule of `create_model` the record did not.

    Raises RequestValidationError (422), listing only the new violations. Fields the Create schema does not have are
    passed through unchecked (they have no creation rule to apply).
    """
    changes = payload.model_dump(exclude_unset=True)
    fields = create_model.model_fields
    before = {name: getattr(record, name, None) for name in fields}
    after = {**before, **{name: value for name, value in changes.items() if name in fields}}
    already = _problems(create_model, before)
    introduced = [error for key, error in _problems(create_model, after).items()
                  if key not in already or (error["loc"] and error["loc"][0] in changes)]
    if introduced:
        raise RequestValidationError([{**error, "loc": ("body", *error["loc"])} for error in introduced])
    return changes


def apply_checked_update(record, payload: BaseModel, create_model: type[BaseModel]) -> dict:
    """Check the update as above, then set each field on the record. Returns the fields set."""
    changes = checked_changes(record, payload, create_model)
    for name, value in changes.items():
        setattr(record, name, value)
    return changes
