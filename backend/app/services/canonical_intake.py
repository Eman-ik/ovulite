"""Mapped ET intake independent of positional legacy imports and ML datasets.

The import's own checks (Phase 1 steps 25 and 26):
* FR2.34: dates are read under the format the import declares (day/month or month/day); ISO dates always read. A
  slashed date with no declared format, or a two-digit year, is refused, never guessed; every date is plausible
  (not in the future, not before 2000).
* FR2.38: placeholders (N/A, -, ?) read as blank; a whole number written as a decimal reads only when the meaning is
  exact (7.0 is 7); several values (7,8), a range (6-7) or a fraction in a whole-number field is refused with the reason.
* FR2.30: a recipient or donor tag that differs from one already recorded (or from another in the file) only in
  spacing, letter case or punctuation is flagged as a possible duplicate; nothing is merged.
* FR2.36: a row whose ET number is already recorded is returned with its record, for its differences to be shown.
"""
import csv
import io
import re
from collections import Counter
from datetime import date
from decimal import Decimal
from typing import Literal, Optional, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app.services.pregnancy_results import normalize_pregnancy_result
from app.services.record_dates import check_record_date
from app.services import upload_limits

DateFormat = Literal["day/month", "month/day"]
PLACEHOLDERS = {"n/a", "na", "-", "--", "?", "??"}
# SRS DR-7: the semen type's recorded spellings. The sorted sex they name is kept in the file as written (FR2.22).
SEMEN_TYPE_SYNONYMS = {"sexed female": "Sexed", "sexed male": "Sexed", "pre sorted for female": "Sexed",
                       "pre sorted for male": "Sexed", "presorted for female": "Sexed", "sorted": "Sexed",
                       "conv": "Conventional", "non sexed": "Conventional", "unsexed": "Conventional"}
UNKNOWN_WORDS = {"unknown", "u", "not recorded", "not known"}
DATE_FIELDS = ("et_date", "pc1_date", "pc2_date", "freezing_date", "opu_date", "ivf_date", "estrus_date",
               "pregnancy_loss_date", "calving_date")


class CanonicalET(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False, extra="forbid")
    et_number: int = Field(gt=0)
    et_date: date
    recipient_tag: str = Field(min_length=1, max_length=50)
    farm_location: str = Field(min_length=1, max_length=200)
    donor_tag: str | None = Field(default=None, max_length=50)
    sire_name: str | None = Field(default=None, max_length=100)
    embryo_stage: int = Field(ge=4, le=8)
    embryo_grade: int = Field(ge=1, le=4)
    fresh_or_frozen: Literal["Fresh", "Frozen"] | None = None
    bc_score: float | None = Field(default=None, ge=1, le=5)
    cl_measure_mm: float | None = Field(default=None, ge=0, le=50)
    cl_side: Literal["Left", "Right"] | None = None
    pc1_date: date | None = None
    pc1_result: Literal["Pregnant", "Open", "Recheck"] | None = None
    recipient_breed: str | None = Field(default=None, max_length=100)
    recipient_age_years: float | None = Field(default=None, ge=0)
    recipient_parity: int | None = Field(default=None, ge=0)
    cow_or_heifer: Literal["Cow", "Heifer"] | None = None
    previous_et_count: int | None = Field(default=None, ge=0)
    previous_et_pregnancies: int | None = Field(default=None, ge=0)
    previous_et_failures: int | None = Field(default=None, ge=0)
    prior_pregnancy_loss: bool | None = None
    donor_breed: str | None = Field(default=None, max_length=100)
    donor_age_years: float | None = Field(default=None, ge=0)
    donor_parity: int | None = Field(default=None, ge=0)
    donor_bcs: float | None = Field(default=None, ge=1, le=5)
    sire_breed: str | None = Field(default=None, max_length=100)
    semen_type: Literal["Conventional", "Sexed", "Unknown"] | None = None
    semen_batch: str | None = Field(default=None, max_length=100)
    embryo_identifier: str | None = Field(default=None, max_length=100)
    embryo_day: int | None = Field(default=None, ge=1)
    production_method: Literal["IVF", "MOET", "Other"] | None = None
    cryopreservation_method: str | None = Field(default=None, max_length=100)
    freezing_date: date | None = None
    opu_date: date | None = None
    ivf_date: date | None = None
    culture_media: str | None = Field(default=None, max_length=100)
    protocol_name: str | None = Field(default=None, max_length=100)
    technician_name: str | None = Field(default=None, max_length=100)
    p4_ng_ml: float | None = Field(default=None, ge=0)
    cl_quality: str | None = Field(default=None, max_length=100)
    estrus_date: date | None = None
    estrus_type: str | None = Field(default=None, max_length=100)
    days_estrus_to_et: float | None = Field(default=None, ge=0)
    heat_observed: bool | None = None
    transfer_side: Literal["Left", "Right"] | None = None
    transfer_location: str | None = Field(default=None, max_length=100)
    transfer_difficulty: str | None = Field(default=None, max_length=100)
    season: str | None = Field(default=None, max_length=50)
    ambient_temperature_c: float | None = Field(default=None, ge=-50, le=60)
    relative_humidity_pct: float | None = Field(default=None, ge=0, le=100)
    pc2_date: date | None = None
    pc2_result: Literal["Pregnant", "Open", "Recheck"] | None = None
    pregnancy_loss: bool | None = None
    pregnancy_loss_date: date | None = None
    calving_date: date | None = None
    calving_outcome: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("fresh_or_frozen", "cl_side", "transfer_side", "cow_or_heifer", "semen_type",
                     "production_method", mode="before")
    @classmethod
    def normalize(cls, value, info):
        # SRS FR2.18: a category is matched whatever its letter case or spacing, with DR-7's synonyms; anything
        # else is passed on, so the field's own rule refuses the row rather than the value being guessed.
        if value is None:
            return None
        key = " ".join(str(value).replace("-", " ").replace("_", " ").split()).lower()
        if info.field_name == "semen_type" and key in SEMEN_TYPE_SYNONYMS:
            return SEMEN_TYPE_SYNONYMS[key]
        allowed = get_args(get_args(CanonicalET.model_fields[info.field_name].annotation)[0])
        return next((choice for choice in allowed if choice.lower() == key), str(value).strip())

    @field_validator("heat_observed", mode="before")
    @classmethod
    def heat_unknown(cls, value):
        # SRS FR2.16, FR2.18: blank (cleaned to None before this) or written as unknown is Unknown, never No.
        if isinstance(value, str) and " ".join(value.split()).lower() in UNKNOWN_WORDS:
            return None
        return value

    @field_validator("pc1_result", "pc2_result", mode="before")
    @classmethod
    def normalize_result(cls, value):
        # Unrecognised text is passed on unchanged, so the Literal rejects the row instead of the value being lost.
        if value is None:
            return None
        return normalize_pregnancy_result(value) or value

    @field_validator("cl_measure_mm")
    @classmethod
    def cl_to_hundredths(cls, value):
        # SRS DR-1: the column holds 0.01 mm (migration 020); a third decimal would be rounded without a word.
        if value is not None and Decimal(str(value)).normalize().as_tuple().exponent < -2:
            raise ValueError("CL measure is recorded to 0.01 mm at most")
        return value

    @field_validator(*DATE_FIELDS)
    @classmethod
    def plausible(cls, value, info):
        # SRS FR2.34, FR4.28: not in the future, not before 1 January 2000.
        return check_record_date(value, info.field_name)

    @model_validator(mode="after")
    def checkpoint(self):
        if self.pc1_date and self.pc1_date < self.et_date:
            raise ValueError("Pregnancy check date must not precede ET date")
        if self.pc1_result in {"Pregnant", "Open"} and not self.pc1_date:
            raise ValueError("A resolved pregnancy outcome requires a checkpoint date")
        if self.pc2_result in {"Pregnant", "Open"} and not self.pc2_date:
            raise ValueError("A resolved second pregnancy outcome requires a checkpoint date")
        if self.pc2_date and self.pc2_date < (self.pc1_date or self.et_date):
            raise ValueError("Second pregnancy check cannot precede first check or transfer")
        for name in ("opu_date", "ivf_date", "freezing_date", "estrus_date"):
            value = getattr(self, name)
            if value and value > self.et_date:
                raise ValueError(f"{name} cannot follow the transfer date")
        if self.opu_date and self.ivf_date and self.ivf_date < self.opu_date:
            raise ValueError("IVF date cannot precede OPU date")
        if self.freezing_date and self.ivf_date and self.freezing_date < self.ivf_date:
            raise ValueError("Freezing date cannot precede IVF date")
        if self.days_estrus_to_et is not None and self.estrus_date and self.days_estrus_to_et != (self.et_date - self.estrus_date).days:
            raise ValueError("Estrus-to-ET interval disagrees with the supplied dates")
        if self.previous_et_count is not None:
            if (self.previous_et_pregnancies or 0) + (self.previous_et_failures or 0) > self.previous_et_count:
                raise ValueError("Previous ET pregnancies and failures exceed the previous ET count")
        for name in ("pregnancy_loss_date", "calving_date"):
            value = getattr(self, name)
            if value and value < self.et_date:
                raise ValueError(f"{name} cannot precede transfer")
        if self.pregnancy_loss_date and self.pregnancy_loss is not True:
            raise ValueError("A loss date requires pregnancy_loss=true")
        return self


def read_csv(text):
    too_large = upload_limits.import_too_large(len(text.encode("utf-8")))  # SEC-8, Appendix F: 20 MB
    if too_large:
        raise ValueError(too_large)
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), dialect=dialect)
    headers = reader.fieldnames or []
    if not headers or len(headers) != len(set(headers)) or any(not h.strip() for h in headers):
        raise ValueError("CSV must have non-empty, unique column names")
    rows = list(reader)
    if not rows:
        raise ValueError("The file has no rows below its header")
    too_many = upload_limits.too_many_rows(len(rows))  # Appendix F: 20,000
    if too_many:
        raise ValueError(too_many)
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise ValueError("Each CSV row must contain the same number of cells as the header")
    return headers, rows


def _kind(name: str) -> str:
    """int, float, date or text, from the canonical field's type."""
    annotation = CanonicalET.model_fields[name].annotation
    kinds = set(get_args(annotation)) or {annotation}
    if date in kinds:
        return "date"
    if int in kinds and float not in kinds:
        return "int"
    if float in kinds:
        return "float"
    return "text"


_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
_SLASHED = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})$")
_RANGE = re.compile(r"^\s*\d+(\.\d+)?\s*[-\u2013]\s*\d+(\.\d+)?\s*$")


def parse_date(raw: str, date_format: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """(ISO date, None) or (None, the reason it is refused). FR2.34: never guessed."""
    if _ISO.match(raw):
        return raw, None
    m = _SLASHED.match(raw)
    if not m:
        return None, f"'{raw}' is not a date in a known form"
    first, second, year = m.groups()
    if len(year) == 2:
        return None, f"'{raw}' has a two-digit year, which is ambiguous; write the year in full"
    if date_format is None:
        return None, f"'{raw}' could be day/month or month/day: declare the import's date format"
    day, month = (first, second) if date_format == "day/month" else (second, first)
    try:
        return date(int(year), int(month), int(day)).isoformat(), None
    except ValueError:
        return None, f"'{raw}' is not a valid date as {date_format}"


def clean_value(name: str, raw: Optional[str], date_format: Optional[str] = None) -> tuple[Optional[str], Optional[str]]:
    """(the value to validate, None) or (None, the reason it is refused). FR2.38: normalized only when exact."""
    if raw is None:
        return None, None
    value = raw.strip()
    if not value or value.lower() in PLACEHOLDERS:
        return None, None
    kind = _kind(name)
    if kind == "date":
        return parse_date(value, date_format)
    if kind in ("int", "float"):
        if _RANGE.match(value):
            return None, f"'{value}' is a range: record one value at the source"
        if re.search(r"[,;/]", value):
            return None, f"'{value}' holds several values (or a decimal comma): record one value with a decimal point"
        if kind == "int":
            m = re.fullmatch(r"(-?\d+)(?:\.(\d+))?", value)
            if m is None:
                return value, None  # not a number at all: the field's own rule refuses it
            if m.group(2) and set(m.group(2)) != {"0"}:
                return None, f"'{value}' is not a whole number"
            return m.group(1), None  # 7.0 is exactly 7
    return value, None


def tag_key(tag: str) -> str:
    """FR2.30: a tag without spacing, letter case or punctuation (`PK-4471` and `pk 4471` share one key)."""
    return re.sub(r"[^0-9a-z]", "", tag.lower())


def near_duplicates(values: list, existing: dict[str, set[str]]) -> list[dict]:
    """FR2.30: rows whose recipient or donor tag matches another spelling, recorded or in the file."""
    found = []
    for field in ("recipient_tag", "donor_tag"):
        spellings: dict[str, set[str]] = {}
        for tag in existing.get(field, set()):
            spellings.setdefault(tag_key(tag), set()).add(tag)
        for _, value in values:
            tag = getattr(value, field)
            if tag:
                spellings.setdefault(tag_key(tag), set()).add(tag)
        for row, value in values:
            tag = getattr(value, field)
            if tag and len(spellings.get(tag_key(tag), set())) > 1:
                found.append({"row": row, "field": field, "value": tag,
                              "matches": sorted(spellings[tag_key(tag)] - {tag})})
    return sorted(found, key=lambda f: (f["row"], f["field"]))


def validate_csv(text: str, mapping: dict, existing: set[int], existing_embryos: set[str] | None = None,
                 date_format: Optional[str] = None, existing_tags: Optional[dict[str, set[str]]] = None):
    headers, rows = read_csv(text)
    unknown = set(mapping) - set(CanonicalET.model_fields)
    if unknown or any(source not in headers for source in mapping.values()):
        raise ValueError("Mapping contains an unknown field or source column")
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("Map each source column only once")
    required = {key for key, field in CanonicalET.model_fields.items() if field.is_required()}
    if not required <= mapping.keys():
        raise ValueError("Map required fields: " + ", ".join(sorted(required - mapping.keys())))
    values, results = [], []
    incomplete = 0
    for index, row in enumerate(rows, 2):
        mapped, problems = {}, []
        for key, source in mapping.items():
            cleaned, problem = clean_value(key, row[source], date_format)
            mapped[key] = cleaned
            if problem:
                problems.append(f"{key}: {problem}")
        incomplete += any(mapped.get(key) is None for key in required)
        if problems:
            results.append({"row": index, "status": "rejected", "errors": problems})
            continue
        try:
            value = CanonicalET.model_validate(mapped)
            values.append((index, value))
        except ValidationError as error:
            results.append({"row": index, "status": "rejected", "errors": [f"{'.'.join(map(str, e['loc'])) or 'record'}: {e['msg']}" for e in error.errors()]})
    counts = Counter(value.et_number for _, value in values)
    embryo_counts = Counter(value.embryo_identifier for _, value in values if value.embryo_identifier)
    accepted, matching = [], []
    for index, value in values:
        in_file = counts[value.et_number] > 1 or bool(value.embryo_identifier and embryo_counts[value.embryo_identifier] > 1)
        embryo_known = bool(value.embryo_identifier and value.embryo_identifier in (existing_embryos or set()))
        if value.et_number in existing and not in_file:
            # FR2.36: the ET number is recorded: shown against its record, skipped unless updated with a reason.
            results.append({"row": index, "status": "matches_existing", "errors": [], "et_number": value.et_number})
            matching.append((index, value))
            continue
        duplicate = in_file or embryo_known
        results.append({"row": index, "status": "duplicate" if duplicate else "accepted", "errors": ["ET number or external embryo identifier repeats in this file, or the embryo identifier is already recorded"] if duplicate else []})
        if not duplicate:
            accepted.append((index, value))
    flagged = near_duplicates(accepted, existing_tags or {})
    for result in results:
        result["warnings"] = [f"{f['field']} '{f['value']}' may be {', '.join(repr(m) for m in f['matches'])} (FR2.30)"
                              for f in flagged if f["row"] == result["row"]]
    summary = Counter(result["status"] for result in results)
    return accepted, {"schema_version": "2.1", "total": len(rows), "accepted": summary["accepted"], "rejected": summary["rejected"], "duplicate": summary["duplicate"],
                      "matches_existing": summary["matches_existing"], "near_duplicates": flagged,
                      "date_format": date_format, "_matching": matching,
                      "missing_by_field": {key: sum(not row.get(mapping.get(key), "").strip() for row in rows) for key in CanonicalET.model_fields},
                      "unmapped_columns": [header for header in headers if header not in mapping.values()],
                      "incomplete": incomplete,
                      "rows": sorted(results, key=lambda result: result["row"])}


def near_duplicate_tag(db, model, organization_id: int, tag: str, confirmed: bool) -> None:
    """FR2.30 on entry: refuse a tag that another recorded animal of this kind writes differently (`PK-4471`,
    `pk 4471`) unless the person confirms it is another animal. Nothing is merged."""
    if confirmed:
        return
    from fastapi import HTTPException

    key = tag_key(tag)
    if not key:
        return
    matches = sorted({t for t, in db.query(model.tag_id).filter(model.organization_id == organization_id)
                      if tag_key(t) == key and t != tag})
    if matches:
        raise HTTPException(409, {"code": "near_duplicate_tag", "matches": matches,
                                  "message": f"'{tag}' may be the animal recorded as {', '.join(repr(m) for m in matches)}: "
                                             "the tags differ only in spacing, letter case or punctuation (SRS FR2.30)."})
