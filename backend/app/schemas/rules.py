"""The limits a written field keeps, stated once (SRS SEC-14, FR4.28; DEC-151).

Used on what is written (the `*Create` and `*Base` models), never on an answer: a stored row that breaks a rule written later
must still be readable. What a column can hold (a text's length, a number's size) is `app/services/column_limits.py`, on
every flush. `tests/regression/test_input_rules.py` fails on a request field that has none of these.
"""
import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Literal, Optional

from pydantic import AfterValidator, BeforeValidator, Field

from app.services.record_dates import check_record_date

EARLIEST_BIRTH = date(1980, 1, 1)
STORED_YEARS = 50
TIME_OF_DAY = r"^([01]\d|2[0-3]):[0-5]\d$"


# ── Text ─────────────────────────────────────────────────────────────────────

def _storable(value: str) -> str:
    if "\x00" in value:
        raise ValueError("This holds a character that cannot be stored")
    return value


def _written(value: str) -> str:
    value = _storable(value).strip()
    if not value:
        raise ValueError("This must be written: it cannot be empty or only spaces")
    return value


def _blank_is_none(value):
    return None if isinstance(value, str) and not value.strip() else value


Written = Annotated[str, AfterValidator(_written)]           # a name, a tag, a reason: something is written
PlainText = Annotated[str, AfterValidator(_storable)]
BlankIsNone = BeforeValidator(_blank_is_none)                # a choice left empty is not chosen
OptionalCode = Annotated[Optional[str], Field(max_length=50), BlankIsNone]  # a blank code is no code, and two are not the same


def _email(value: Optional[str]) -> Optional[str]:
    if value is not None and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value.strip()):
        raise ValueError("Give an email address, such as name@example.com, or leave it empty")
    return value.strip() if value is not None else None


def _phone(value: Optional[str]) -> Optional[str]:
    if value is not None and len(re.sub(r"\D", "", value)) < 7:
        raise ValueError("Give a phone number that can be called, such as 0300-1234567, or leave it empty")
    return value


ContactEmail = Annotated[Optional[str], Field(max_length=200), AfterValidator(_email), BlankIsNone]
ContactPhone = Annotated[Optional[str], Field(max_length=50), AfterValidator(_phone), BlankIsNone]


# ── Choices (the database's own, in words rather than a server error) ─────────

SireSemen = Annotated[Optional[Literal["Conventional", "Sexed", "Unknown"]], BlankIsNone]
CowOrHeifer = Annotated[Optional[Literal["Cow", "Heifer"]], BlankIsNone]
ReproductiveStatus = Annotated[Optional[Literal["Cycling", "Anestrus", "Pregnant", "Open", "Culled"]], BlankIsNone]


def _unknown_is_none(value):
    return None if isinstance(value, str) and value.strip() in ("", "Unknown") else value


Side = Annotated[Optional[Literal["Left", "Right"]], BeforeValidator(_unknown_is_none)]  # "Unknown" is not entered (FR5.22)
FreshOrFrozen = Annotated[Optional[Literal["Fresh", "Frozen"]], BeforeValidator(_unknown_is_none)]


# ── Numbers ──────────────────────────────────────────────────────────────────

Count = Annotated[int, Field(ge=0, le=500)]                  # follicles, oocytes or embryos of one session or batch
HeatDay = Annotated[int, Field(ge=-5, le=30)]                # days from heat to transfer (FormPredictionInputs' limits)
PregnantDays = Annotated[int, Field(ge=0, le=330)]
EtNumber = Annotated[int, Field(ge=1, le=999_999_999)]
Epd = Annotated[Decimal, Field(ge=-50, le=50, allow_inf_nan=False)]


# ── Dates ────────────────────────────────────────────────────────────────────

def _birth(value: date) -> date:
    if value > date.today():
        raise ValueError("A birth date cannot be in the future")
    if value < EARLIEST_BIRTH:
        raise ValueError(f"A birth date cannot be before {EARLIEST_BIRTH.year}")
    return value


def _until(days: int, words: str):
    def check(value: date) -> date:
        if value > date.today():
            if value > date.today() + timedelta(days=days):
                raise ValueError(f"The date cannot be more than {words} ahead")
            return value
        return check_record_date(value, "The date")
    return check


RecordDate = Annotated[date, AfterValidator(lambda v: check_record_date(v, "The date"))]  # it happened: FR4.28
BirthDate = Annotated[date, AfterValidator(_birth)]
WithinAYear = Annotated[date, AfterValidator(_until(366, "a year"))]                      # it may be planned
StoredUntil = Annotated[date, AfterValidator(_until(STORED_YEARS * 366, f"{STORED_YEARS} years"))]
