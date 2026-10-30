"""Minimal, dependency-free .ods reader.

Returns, per sheet, a list of rows; each row is a list of cell values where a
value is None, str, float, or a ('date', 'YYYY-MM-DD[THH:MM:SS]') tuple. Cell
values are taken from the typed office:value / office:date-value attributes
when present, so a date is a date and a number is a number, not their
displayed text. Trailing empty rows/columns created by "repeated" runs are
not expanded.
"""
import zipfile
import xml.etree.ElementTree as ET

NS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}
T = "{%s}" % NS["table"]
O = "{%s}" % NS["office"]
X = "{%s}" % NS["text"]

MAX_REPEAT = 200  # repeated runs longer than this are trailing filler


def _text(el):
    parts = []

    def walk(e):
        if e.tag == X + "s":
            parts.append(" " * int(e.get(X + "c", "1")))
        elif e.tag == X + "tab":
            parts.append("\t")
        elif e.tag == X + "line-break":
            parts.append("\n")
        if e.text and e.tag != X + "s":
            parts.append(e.text)
        for c in e:
            walk(c)
            if c.tail:
                parts.append(c.tail)

    paras = []
    for p in el.findall(X + "p"):
        parts = []
        walk(p)
        paras.append("".join(parts))
    return "\n".join(paras)


def _value(cell):
    vt = cell.get(O + "value-type")
    if vt in ("float", "percentage", "currency"):
        return float(cell.get(O + "value"))
    if vt == "date":
        return ("date", cell.get(O + "date-value"))
    if vt == "time":
        return ("time", cell.get(O + "time-value"))
    if vt == "boolean":
        return cell.get(O + "boolean-value") == "true"
    t = _text(cell)
    return t if t != "" else None


def read_ods(path, display=False):
    """display=True returns each cell's shown text instead of its typed value
    (used for identifiers, which a spreadsheet may have turned into dates)."""
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("content.xml"))
    sheets = []
    for table in root.iter(T + "table"):
        name = table.get(T + "name")
        rows = []
        for row in table.iter(T + "table-row"):
            rrep = int(row.get(T + "number-rows-repeated", "1"))
            cells = []
            for cell in row:
                if cell.tag not in (T + "table-cell", T + "covered-table-cell"):
                    continue
                crep = int(cell.get(T + "number-columns-repeated", "1"))
                if cell.tag != T + "table-cell":
                    v = None
                elif display:
                    t = _text(cell)
                    v = t if t != "" else None
                else:
                    v = _value(cell)
                if v is None and crep > MAX_REPEAT:
                    crep = 1
                cells.extend([v] * crep)
            while cells and cells[-1] is None:
                cells.pop()
            if not cells and rrep > MAX_REPEAT:
                rrep = 1
            rows.extend([list(cells) for _ in range(rrep)])
        while rows and not rows[-1]:
            rows.pop()
        sheets.append((name, rows))
    return sheets


def show(v):
    if isinstance(v, tuple):
        return v[1][:10]
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return "" if v is None else str(v)
