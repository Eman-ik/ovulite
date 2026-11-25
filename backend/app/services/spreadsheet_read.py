"""An import file as CSV text: .csv, .xlsx or .ods (SRS FR2.42, FR2.31; Phase 7b, DEC-139).

Read with the standard library only (both spreadsheet formats are zipped XML), so no package is added to the images.

* A CSV must be UTF-8 (with or without its byte-order mark) or UTF-16 with its mark. Anything else is not guessed: the
  answer is a question (`EncodingQuestion`) with the first lines read under each likely encoding, and the person
  confirms one. No garbled text is saved.
* A spreadsheet's identifiers are read as their displayed text (FR2.31): `.ods` keeps the text it shows; `.xlsx` keeps
  numbers, so a whole number is written without `.0` and a zero-padded format (`0000`) keeps its zeros. A date cell
  is written as an ISO date, never as a serial number or in a day-first form.
* The file size and row count are the import's own limits (Appendix F).
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import date, timedelta
from typing import Optional
from xml.etree import ElementTree as ET

from app.services import upload_limits

ENCODINGS = ("utf-8", "windows-1252", "latin-1", "utf-16")
LIKELY = ("windows-1252", "latin-1")  # offered when a CSV is not UTF-8
SHEET_KINDS = {".xlsx": "xlsx", ".ods": "ods"}


class ReadRefused(ValueError):
    """A file the import cannot read, with the reason (fixed text, nothing from a parser)."""


class EncodingQuestion(Exception):
    def __init__(self, samples: dict[str, str]):
        super().__init__("This file is not UTF-8. Choose the encoding under which its text reads correctly.")
        self.samples = samples


def read_upload(filename: str, data: bytes, encoding: Optional[str] = None, sheet: Optional[str] = None) -> dict:
    too_large = upload_limits.import_too_large(len(data))
    if too_large:
        raise ReadRefused(too_large)
    if not data.strip():
        raise ReadRefused("The file is empty")
    suffix = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if suffix in SHEET_KINDS:
        try:
            sheets, rows, chosen = (_xlsx if suffix == ".xlsx" else _ods)(data, sheet)
        except ReadRefused:
            raise
        except Exception:  # whatever the parser says, the answer names no detail of it (SEC-18)
            raise ReadRefused(f"This is not a readable {suffix} file")
        return {"kind": SHEET_KINDS[suffix], "csv_text": _as_csv(rows), "encoding": None, "sheets": sheets,
                "sheet": chosen}
    if suffix not in (".csv", ".txt"):
        raise ReadRefused("Choose a .csv, .xlsx or .ods file")
    text, used = _decode(data, encoding)
    return {"kind": "csv", "csv_text": text, "encoding": used, "sheets": [], "sheet": None}


def _decode(data: bytes, encoding: Optional[str]) -> tuple[str, str]:
    if encoding is not None:
        if encoding not in ENCODINGS:
            raise ReadRefused("Choose one of: " + ", ".join(ENCODINGS))
        try:
            return data.decode("utf-8-sig" if encoding == "utf-8" else encoding), encoding
        except UnicodeDecodeError:
            raise ReadRefused(f"The file cannot be read as {encoding}")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "utf-16"
    try:
        return data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        pass
    samples = {}
    for candidate in LIKELY:
        try:
            samples[candidate] = "\n".join(data.decode(candidate).splitlines()[:4])
        except UnicodeDecodeError:
            continue
    raise EncodingQuestion(samples)


def _as_csv(rows: list[list[str]]) -> str:
    rows = [r for r in rows if any(cell.strip() for cell in r)]  # a blank sheet row is not a record
    if not rows:
        return ""
    width = len(rows[0])
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    for row in rows:
        writer.writerow(row + [""] * (width - len(row)))
    return out.getvalue()


def _rows_limit(count: int) -> None:
    too_many = upload_limits.too_many_rows(count - 1)  # the header is not a row
    if too_many:
        raise ReadRefused(too_many)


def _trim(cells: list[str]) -> list[str]:
    while cells and not cells[-1].strip():
        cells.pop()
    return cells


# ── .ods ────────────────────────────────────────────────────────────────────

_T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
_O = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
_TX = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"


def _ods_text(cell) -> str:
    if cell.get(_O + "value-type") == "date":
        return (cell.get(_O + "date-value") or "")[:10]  # ISO, whatever the cell shows
    return "\n".join("".join(p.itertext()) for p in cell.iter(_TX + "p"))


def _ods(data: bytes, sheet: Optional[str]):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ET.fromstring(z.read("content.xml"))
    tables = list(root.iter(_T + "table"))
    names = [t.get(_T + "name") or f"Sheet {i + 1}" for i, t in enumerate(tables)]
    if not tables:
        raise ReadRefused("The file has no sheet")
    index = _choose(names, sheet)
    rows = []
    for row in tables[index].iter(_T + "table-row"):
        cells, gap = [], 0
        for cell in row:
            if cell.tag not in (_T + "table-cell", _T + "covered-table-cell"):
                continue
            repeat = int(cell.get(_T + "number-columns-repeated", "1"))
            text = _ods_text(cell)
            if not text.strip():
                gap += repeat  # held until a value follows: a sheet's trailing blanks are never expanded
                continue
            cells.extend([""] * gap + [text] * min(repeat, 16384))
            gap = 0
        if not cells:
            continue  # blank rows are not records, however many the sheet repeats
        rows.extend([cells] * int(row.get(_T + "number-rows-repeated", "1")))
        _rows_limit(len(rows))
    return names, rows, names[index]


# ── .xlsx ───────────────────────────────────────────────────────────────────

_M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_DATE_IDS = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | set(range(50, 59))


def _date_format(code: str) -> bool:
    plain = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", code).lower()
    return bool(re.search(r"[dy]", plain))


def _styles(z: zipfile.ZipFile) -> list[tuple[bool, Optional[str]]]:
    """Per cell style: (is a date, the number format's code)."""
    if "xl/styles.xml" not in z.namelist():
        return []
    root = ET.fromstring(z.read("xl/styles.xml"))
    codes = {int(f.get("numFmtId")): f.get("formatCode") or "" for f in root.iter(_M + "numFmt")}
    xfs = root.find(_M + "cellXfs")
    out = []
    for xf in (xfs if xfs is not None else []):
        fid = int(xf.get("numFmtId", "0"))
        code = codes.get(fid)
        out.append((fid in _DATE_IDS or (code is not None and _date_format(code)), code))
    return out


def _number(raw: str, code: Optional[str]) -> str:
    value = float(raw)
    if code and re.fullmatch(r"0+", code) and value.is_integer():
        return str(int(value)).zfill(len(code))  # a tag shown as 0012 stays 0012
    if value.is_integer():
        return str(int(value))
    return format(value, ".15g")


def _column(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def _xlsx(data: bytes, sheet: Optional[str]):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        workbook = ET.fromstring(z.read("xl/workbook.xml"))
        epoch = date(1904, 1, 1) if any(p.get("date1904") in ("1", "true") for p in workbook.iter(_M + "workbookPr")) \
            else date(1899, 12, 30)
        sheets = [(s.get("name"), s.get(_R + "id")) for s in workbook.iter(_M + "sheet")]
        if not sheets:
            raise ReadRefused("The file has no sheet")
        rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        names = [name for name, _ in sheets]
        index = _choose(names, sheet)
        target = rels[sheets[index][1]].lstrip("/")
        path = target if target.startswith("xl/") else "xl/" + target
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(_M + "si"):
                shared.append("".join(t.text or "" for t in si.iter(_M + "t")))
        styles = _styles(z)
        root = ET.fromstring(z.read(path))
    rows: list[list[str]] = []
    for row in root.iter(_M + "row"):
        cells: dict[int, str] = {}
        for c in row.iter(_M + "c"):
            kind, v = c.get("t"), c.find(_M + "v")
            raw = v.text if v is not None else None
            if kind == "s" and raw is not None:
                text = shared[int(raw)]
            elif kind == "inlineStr":
                text = "".join(t.text or "" for t in c.iter(_M + "t"))
            elif kind in ("str", "e"):
                text = raw or ""
            elif kind == "b":
                text = "TRUE" if raw == "1" else "FALSE" if raw == "0" else ""
            elif kind == "d":
                text = (raw or "")[:10]
            elif raw is None:
                text = ""
            else:
                style = styles[int(c.get("s", "0"))] if styles and int(c.get("s", "0")) < len(styles) else (False, None)
                if style[0]:
                    text = (epoch + timedelta(days=int(float(raw)))).isoformat()
                else:
                    text = _number(raw, style[1])
            if text.strip():
                cells[_column(c.get("r"))] = text
        if cells:
            rows.append(_trim([cells.get(i, "") for i in range(max(cells) + 1)]))
            _rows_limit(len(rows))
    return names, rows, names[index]


def _choose(names: list[str], sheet: Optional[str]) -> int:
    if sheet is None:
        return 0
    if sheet not in names:
        raise ReadRefused(f"The file has no sheet named '{sheet}'")
    return names.index(sheet)
