"""A dataset export as PDF or JSON (SRS FR10.2; Phase 4f, DEC-134). CSV stays in `app/api/reports.py`.

The same rows and the same opening lines as the CSV (FR10.7: the dataset, when, who, the filters, the number of rows), so
a PDF or a JSON file can never say something the CSV does not. A PDF is for reading and printing: A4 landscape, every
column, long text wrapped. JSON keeps the values as the API gives them (dates as ISO text).
"""
from __future__ import annotations

import io
import json
from datetime import date, datetime
from decimal import Decimal


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def as_json(dataset: str, description: list[str], rows: list[dict]) -> bytes:
    def plain(value):
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        if isinstance(value, Decimal):
            return str(value)
        return value
    body = {"dataset": dataset, "description": description, "rows": [{k: plain(v) for k, v in r.items()} for r in rows]}
    return json.dumps(body, ensure_ascii=False, indent=1).encode("utf-8")


def as_pdf(title: str, description: list[str], rows: list[dict]) -> bytes:
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    small = styles["BodyText"].clone("small", fontSize=6.5, leading=8)
    note = styles["BodyText"].clone("note", fontSize=8, leading=10)
    ink, rule, band = colors.HexColor("#2E3645"), colors.HexColor("#B2CDDF"), colors.HexColor("#EAF1F1")
    out = io.BytesIO()
    page = landscape(A4)
    doc = SimpleDocTemplate(out, pagesize=page, leftMargin=10 * mm, rightMargin=10 * mm, topMargin=10 * mm,
                            bottomMargin=10 * mm, title=title, author="Ovulite")
    story = [Paragraph(escape(title), styles["Title"])]
    story += [Paragraph(escape(line), note) for line in description]
    story.append(Spacer(1, 4 * mm))
    if not rows:
        story.append(Paragraph("No rows matched.", note))
    else:
        headings = list(rows[0].keys())
        width = (page[0] - 20 * mm) / len(headings)

        def cell(value):
            text = _text(value)
            # Short values as plain strings (fast); long ones wrapped in their column.
            return Paragraph(escape(text), small) if len(text) > 14 else text

        table = Table([[Paragraph(f"<b>{escape(h)}</b>", small) for h in headings]]
                      + [[cell(r.get(h)) for h in headings] for r in rows],
                      colWidths=[width] * len(headings), repeatRows=1)
        table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), band), ("TEXTCOLOR", (0, 0), (-1, -1), ink),
                                   ("FONTSIZE", (0, 1), (-1, -1), 6.5), ("LINEBELOW", (0, 0), (-1, -1), 0.3, rule),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 2),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
        story.append(table)
    doc.build(story)
    return out.getvalue()


import re  # noqa: E402

FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value):
    """A text value a spreadsheet would run as a formula, made plain text with a leading apostrophe (FR10.11).

    Numbers are left alone: -3 is a number to a spreadsheet, not a formula.
    """
    if isinstance(value, str) and value.startswith(FORMULA_START):
        return "'" + value
    return value


def _plain(text: str) -> str:
    """A description line that a spreadsheet cannot split into cells or read as a formula."""
    return re.sub(r'[,"\r\n]+', " ", text).strip()
