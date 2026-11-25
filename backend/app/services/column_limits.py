"""What a column can hold, checked before it is written (SRS SEC-14, SEC-18, FR2.46; DEC-151).

A text longer than its column, a number the column cannot hold or a character PostgreSQL cannot store used to reach the
database, whose refusal came back as a server error. The rule is enforced here, on every flush, for every write path (the
API, the importers and scripts alike), as the tenancy guard is, so a new column needs nothing written for it. SQLite, which
the tests use, has no such limits of its own: it keeps the same rule this way.
"""
from decimal import Decimal, InvalidOperation

from sqlalchemy import BigInteger, Integer, Numeric, String, event, inspect
from sqlalchemy.orm import Session as SASession
from sqlalchemy.types import Float

LARGEST_INTEGER = 2 ** 31 - 1


class CannotBeStored(Exception):
    """A value its column cannot hold. The sentence names the field and the limit, never the value (SEC-18)."""

    def __init__(self, field: str, limit: str):
        self.field = field
        super().__init__(f"{field.replace('_', ' ').capitalize()} {limit}")


def problem(kind, value) -> str | None:
    """Why a column of type `kind` cannot hold `value`, or None."""
    if isinstance(value, str) and isinstance(kind, String):
        if "\x00" in value:
            return "holds a character that cannot be stored"
        if kind.length and len(value) > kind.length:
            return f"can hold at most {kind.length} characters"
    elif isinstance(kind, Integer) and not isinstance(kind, BigInteger) and isinstance(value, int):
        if abs(value) > LARGEST_INTEGER:
            return "is too large a number"
    elif isinstance(kind, Numeric) and not isinstance(kind, Float) and kind.precision and isinstance(value, (int, float, Decimal)):
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            return "is not a number"
        if not number.is_finite():
            return "is not a number"
        if abs(number) >= Decimal(10) ** (kind.precision - (kind.scale or 0)):
            return "is too large a number"
    return None


@event.listens_for(SASession, "before_flush")
def _refuse_what_cannot_be_stored(session, _flush_context, _instances):
    for instance in [*session.new, *session.dirty]:
        state = inspect(instance)
        new = instance in session.new
        for prop in state.mapper.column_attrs:
            value = state.dict.get(prop.key)
            if not isinstance(value, (str, int, float, Decimal)) or isinstance(value, bool):
                continue
            if not new and not state.attrs[prop.key].history.has_changes():
                continue
            limit = problem(prop.columns[0].type, value)
            if limit:
                raise CannotBeStored(prop.key, limit)
