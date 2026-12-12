"""A client report, for a client or one of its orders (SRS FR10.14; demo critical path step 8, DEC-107).

Built from the records only: each transfer and insemination (date, farm, recipient tag, donor, sire, embryo type,
first and second check, loss or calving), the order's progress as the orders screens compute it (FR2.56,
``order_progress``), and the client's frozen embryos with their storage end dates, with an "as of" time and the
definitions the figures follow. It shows only that client's records: the client's own transfers and inseminations,
and those linked to the client's orders. ``as_csv`` and ``as_pdf`` render the same content.

Not kept yet: which report was produced when, by whom, and the file itself (FR10.15), or corrections made after a
report was sent (FR10.16).
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.models.calving_record import CalvingRecord
from app.models.client import Client
from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.insemination import InseminationCheck, InseminationCycle
from app.models.laboratory import Laboratory
from app.models.sire import Sire
from app.services import order_progress
from app.services.pregnancy_results import normalize_pregnancy_result
from app.services.transfer_labels import lost_text
from app.services.embryo_codes import label as embryo_label

RESULT_TEXT = {"Pregnant": "Pregnant", "Open": "Open (not pregnant)", "Recheck": "Recheck", "Lost": "Lost"}
OUTCOME_TEXT = {"Live Birth": "Calving: live birth", "Stillbirth": "Calving: stillbirth", "Abortion": "Pregnancy lost (abortion)"}
COLUMNS = ["record", "reference", "date", "farm", "recipient_or_cow", "donor", "sire", "embryo_type", "first_check",
           "second_check", "loss_or_calving", "order", "order_line"]
HEADINGS = ["Record", "Reference", "Date", "Farm", "Recipient or cow", "Donor", "Sire", "Embryo", "First check",
            "Second check", "Loss or calving", "Order", "Line"]
EMBRYO_COLUMNS = ["embryo", "order_line", "stage", "grade", "frozen_on", "storage_ends", "past_storage_end", "where"]

DEFINITIONS = [
    ("First check, second check", "The pregnancy checks after the transfer or insemination, with the date and the "
                                  "result as recorded. \"Open\" means not pregnant. A blank result is not yet known."),
    ("Loss or calving", "A loss or calving as recorded. \"Date not recorded\" is kept as written; no date is estimated."),
    ("Lost to follow-up", "The cow could not be checked (sold, died or moved); this is not a result."),
    ("Confirmed (delivered)", "Pregnant under the order's own definition: the second check (PC2) for a new order, the "
                              "programme's commitment; a calving is welcome, not the promise. An order that records "
                              "none counts no confirmed pregnancy; \"Not counted\" says so instead of a number."),
    ("Handed over", "A confirmed pregnancy an administrator recorded as handed to the client, with its day."),
    ("Embryos discarded without storage", "On an order with no embryo storage, the fresh embryos left after the "
                                          "transfer, discarded by the laboratory."),
    ("Figures from the order sheets", "Shown beside the counts from the records and never added to them."),
    ("Embryos in storage", "The client's frozen embryos, with the date their storage ends."),
]


def _check(when: Optional[date], result: Optional[str]) -> Optional[str]:
    result = normalize_pregnancy_result(result) if result not in RESULT_TEXT else result
    if not when and not result:
        return None
    text = RESULT_TEXT.get(result, "No result yet") if result else "No result yet"
    return f"{when.isoformat()}: {text}" if when else f"date not recorded: {text}"


def _outcome(calvings: list[CalvingRecord]) -> Optional[str]:
    parts = []
    for c in calvings:
        text = OUTCOME_TEXT.get(c.outcome, c.outcome)
        when = c.calving_date.isoformat() if c.calving_date else (
            f"date not recorded (written \"{c.recorded_as}\")" if c.recorded_as else "date not recorded")
        parts.append(f"{text}, {when}")
    return "; ".join(parts) or None


def build(db: Session, user, client_id: Optional[int] = None, order_id: Optional[int] = None) -> dict:
    """The report's content. One of client_id or order_id; an order's report covers that order only."""
    org = user.organization_id
    order = None
    if order_id is not None:
        order = db.query(ClientOrder).filter(ClientOrder.order_id == order_id, ClientOrder.organization_id == org).first()
        if order is None:
            raise HTTPException(404, "Order not found in your organization")
        client_id = order.client_id
    client = db.query(Client).filter(Client.client_id == client_id, Client.organization_id == org).first()
    if client is None:
        raise HTTPException(404, "Client not found in your organization")

    orders = [order] if order else (db.query(ClientOrder).filter(ClientOrder.client_id == client.client_id,
                                                                 ClientOrder.organization_id == org)
                                    .order_by(ClientOrder.order_date, ClientOrder.order_id).all())
    lines = {line.line_id: line for line in db.query(ClientOrderLine).filter(
        ClientOrderLine.order_id.in_([o.order_id for o in orders]), ClientOrderLine.organization_id == org)} \
        if orders else {}
    order_of = {o.order_id: o for o in orders}

    def line_text(line_id: Optional[int]) -> tuple[Optional[str], Optional[str]]:
        line = lines.get(line_id)
        if line is None:
            return None, None
        o = order_of[line.order_id]
        return (o.code or f"Order {o.order_id}",
                f"Line {line.line_number}" if line.line_number is not None else f"Line record {line.line_id}")

    # The client's records: its own, and those serving its orders. An order's report: those serving that order.
    serving = ETTransfer.order_line_id.in_(list(lines)) if lines else None
    owned = ETTransfer.client_id == client.client_id
    t_filter = serving if order else (owned | serving if serving is not None else owned)
    transfers = [] if t_filter is None else (
        db.query(ETTransfer).options(joinedload(ETTransfer.recipient),
                                     joinedload(ETTransfer.embryo).joinedload(Embryo.donor),
                                     joinedload(ETTransfer.embryo).joinedload(Embryo.sire))
        .filter(ETTransfer.organization_id == org, t_filter).order_by(ETTransfer.et_date, ETTransfer.et_number).all())
    calvings: dict[int, list[CalvingRecord]] = {}
    if transfers:
        for c in db.query(CalvingRecord).filter(CalvingRecord.transfer_id.in_([t.transfer_id for t in transfers]),
                                                CalvingRecord.organization_id == org):
            calvings.setdefault(c.transfer_id, []).append(c)

    c_serving = InseminationCycle.order_line_id.in_(list(lines)) if lines else None
    c_owned = InseminationCycle.client_id == client.client_id
    c_filter = c_serving if order else (c_owned | c_serving if c_serving is not None else c_owned)
    cycles = [] if c_filter is None else (
        db.query(InseminationCycle).filter(InseminationCycle.organization_id == org, c_filter)
        .order_by(InseminationCycle.insemination_date, InseminationCycle.cycle_id).all())
    checks: dict[int, list[InseminationCheck]] = {}
    sires, farms = {}, {}
    if cycles:
        for k in (db.query(InseminationCheck).filter(InseminationCheck.cycle_id.in_([c.cycle_id for c in cycles]),
                                                     InseminationCheck.organization_id == org)
                  .order_by(InseminationCheck.check_date, InseminationCheck.check_id)):
            checks.setdefault(k.cycle_id, []).append(k)
        sires = dict(db.query(Sire.sire_id, Sire.name).filter(
            Sire.sire_id.in_({c.sire_id for c in cycles} - {None}), Sire.organization_id == org))
        farms = dict(db.query(Laboratory.laboratory_id, Laboratory.name).filter(
            Laboratory.laboratory_id.in_({c.laboratory_id for c in cycles} - {None}), Laboratory.organization_id == org))

    rows = []
    for t in transfers:
        o, line = line_text(t.order_line_id)
        lost = lost_text(t)  # lost to follow-up with its reason, or a failed transfer (DEC-186)
        rows.append({
            "record": "Embryo transfer",
            "reference": f"ET {t.et_number}" if t.et_number is not None else f"Transfer record {t.transfer_id}",
            "date": t.et_date.isoformat() if t.et_date else None,
            "farm": t.farm_location,
            "recipient_or_cow": t.recipient.tag_id if t.recipient else None,
            "donor": t.embryo.donor.tag_id if t.embryo and t.embryo.donor else None,
            "sire": t.embryo.sire.name if t.embryo and t.embryo.sire else None,
            "embryo_type": t.embryo.fresh_or_frozen if t.embryo else None,
            "first_check": _check(t.pc1_date, t.pc1_result),
            "second_check": _check(t.pc2_date, t.pc2_result),
            "loss_or_calving": "; ".join(p for p in (_outcome(calvings.get(t.transfer_id, [])), lost) if p) or None,
            "order": o, "order_line": line,
        })
    for c in cycles:
        o, line = line_text(c.order_line_id)
        found = checks.get(c.cycle_id, [])
        rows.append({
            "record": "Insemination",
            "reference": c.code or f"Insemination {c.cycle_id}",
            "date": c.insemination_date.isoformat() if c.insemination_date else None,
            "farm": farms.get(c.laboratory_id),
            "recipient_or_cow": c.animal_tag,
            "donor": None,
            "sire": sires.get(c.sire_id) or c.sire_recorded,
            "embryo_type": None,
            "first_check": _check(found[0].check_date, found[0].result) if found else None,
            "second_check": _check(found[1].check_date, found[1].result) if len(found) > 1 else None,
            "loss_or_calving": None,
            "order": o, "order_line": line,
        })

    progress = []
    for o in orders:
        p = order_progress.progress(db, o, org)
        status = "Closed (partly delivered)" if o.status == "Closed" else o.status  # DEC-182
        progress.append({"order": o.code or f"Order {o.order_id}", "status": status,
                         "ordered": o.pregnancies_ordered, "definition": p["definition"],
                         "definition_missing": p["definition_missing"], "delivered": p["delivered"],
                         "delivered_then_lost": p["delivered_then_lost"], "pregnant": p["pregnant"],
                         "awaiting": p["awaiting"], "failed": p["failed"], "lost": p["lost"],
                         "lost_to_follow_up": p["lost_to_follow_up"], "still_to_deliver": p["still_to_deliver"],
                         "linked": p["linked"], "differences": p["differences"]})

    stored = (order_progress.embryos_in_storage(db, order, list(lines), org) if order else
              [{"embryo_id": e.embryo_id, "order_line_id": e.order_line_id, "stage": e.stage, "grade": e.grade,
                "freezing_date": e.freezing_date, "storage_end_date": e.storage_end_date,
                "past_storage_end": bool(e.storage_end_date and e.storage_end_date < date.today()),
                "location": e.storage_location.label if e.storage_location else None}
               for e in db.query(Embryo).filter(Embryo.organization_id == org, Embryo.status == "Frozen",
                                                Embryo.owner_client_id == client.client_id)
               .order_by(Embryo.storage_end_date, Embryo.embryo_id)])
    embryos = [{"embryo": f"Embryo {e['embryo_id']}", "order_line": line_text(e["order_line_id"])[1],
                "stage": e["stage"], "grade": e["grade"],
                "frozen_on": e["freezing_date"].isoformat() if e["freezing_date"] else None,
                "storage_ends": e["storage_end_date"].isoformat() if e["storage_end_date"] else None,
                "past_storage_end": "yes" if e["past_storage_end"] else "no", "where": e["location"]} for e in stored]

    # DEC-176: the pregnancies handed over, and the embryos discarded because the order kept no storage; DEC-182: or
    # because the order was cancelled or closed (order_ending writes "Order <code> cancelled: ..." or "... closed: ...").
    handovers, discarded = [], []
    for o in orders:
        for d in order_progress.progress(db, o, org)["deliveries"]:
            handovers.append({"order": o.code or f"Order {o.order_id}", "record": d["label"],
                              "on": d["delivered_on"].isoformat(), "note": d["note"]})
    if lines:
        for e in (db.query(Embryo).filter(Embryo.organization_id == org, Embryo.order_line_id.in_(list(lines)),
                                          Embryo.status == "Discarded",
                                          or_(Embryo.discarded_reason.like("Client: no storage%"),
                                              Embryo.discarded_reason.like("Order % cancelled: %"),
                                              Embryo.discarded_reason.like("Order % closed: %")))
                  .order_by(Embryo.embryo_id)):
            o, line = line_text(e.order_line_id)
            discarded.append({"order": o, "order_line": line, "embryo": f"Embryo {embryo_label(e)}",
                              "reason": e.discarded_reason})

    now = datetime.now(timezone.utc)
    return {
        "client_id": client.client_id,  # for the archive (FR10.15); not printed
        "order_id": order.order_id if order else None,
        "client": client.name,
        "order": (order.code or f"Order {order.order_id}") if order else None,
        "scope": f"Order {order.code or order.order_id} of {client.name}" if order else f"All records of {client.name}",
        "as_of": now.strftime("%Y-%m-%d %H:%M UTC"),
        "produced_by": f"{user.username} ({user.role})",
        "organization": user.organization.name if user.organization else None,
        "records": rows,
        "transfers": len(transfers),
        "inseminations": len(cycles),
        "progress": progress,
        "embryos": embryos,
        "handovers": handovers,
        "discarded": discarded,
        "definitions": DEFINITIONS,
    }


def filename(report: dict, extension: str) -> str:
    stem = report["order"] or report["client"]
    safe = "".join(ch if ch.isalnum() else "-" for ch in stem).strip("-").lower() or "client"
    return f"ovulite-client-report-{safe}-{date.today().isoformat()}.{extension}"


def _progress_line(p: dict) -> str:
    delivered = "not counted (the order records no definition of a delivered pregnancy)" if p["delivered"] is None \
        else str(p["delivered"])
    still = "not counted" if p["still_to_deliver"] is None else str(p["still_to_deliver"])
    # No comma: the "#" lines turn commas into spaces so a spreadsheet cannot split them (reports._plain).
    pregnant = f"pregnant but not counted as delivered {p['pregnant']}; " if p["delivered"] is None else ""
    return (f"{p['order']} ({p['status']}): ordered {p['ordered'] if p['ordered'] is not None else 'not recorded'}; "
            f"delivered {delivered}; {pregnant}still to deliver {still}; awaiting a check {p['awaiting']}; "
            f"not pregnant at the first check {p['failed']}; lost {p['lost']}; lost to follow-up "
            f"{p['lost_to_follow_up']}; linked records {p['linked']}")


def as_csv(report: dict) -> str:
    """The records as rows; the report's scope, progress, embryos and definitions on lines beginning "#" (FR10.7).
    Read it with pandas.read_csv(path, comment="#")."""
    from app.services.export_render import _plain, safe_cell

    head = [f"Ovulite client report: {report['scope']}",
            f"As of {report['as_of']}; produced by {report['produced_by']}",
            f"Source: the Ovulite database of {report['organization'] or 'this organization'}; this client's records only",
            f"Rows: {len(report['records'])} ({report['transfers']} transfers and {report['inseminations']} inseminations)"]
    head += [f"Progress: {_progress_line(p)}" for p in report["progress"]]
    head += [f"Counts as delivered for {p['order']}: {p['definition'] or 'not recorded'}" for p in report["progress"]]
    head += [f"Embryo in storage: {e['embryo']}; frozen on {e['frozen_on'] or 'not recorded'}; storage ends "
             f"{e['storage_ends'] or 'not recorded'}{' (past)' if e['past_storage_end'] == 'yes' else ''}; "
             f"{e['where'] or 'place not recorded'}" for e in report["embryos"]] or ["Embryos in storage: none"]
    head += [f"Handed over: {h['record']} of {h['order']} on {h['on']}{' (' + h['note'] + ')' if h['note'] else ''}"
             for h in report.get("handovers", [])] or ["Handed over: none"]
    head += [f"Discarded without storage: {d['embryo']} of {d['order']} {d['order_line'] or ''}".rstrip()
             for d in report.get("discarded", [])]
    head += [f"Definition: {term}: {meaning}" for term, meaning in report["definitions"]]
    head.append("Text that begins with = + - or @ starts with an apostrophe so a spreadsheet does not run it as a formula")
    buffer = io.StringIO()
    for line in head:
        buffer.write(f"# {_plain(line)}\n")
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerows({key: safe_cell(row[key]) for key in COLUMNS} for row in report["records"])
    if not report["records"]:
        buffer.write("# No transfer or insemination is recorded for this client\n")
    return buffer.getvalue()


def as_pdf(report: dict) -> bytes:
    """The same content as a printable PDF (A4 landscape)."""
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    small = styles["BodyText"].clone("small", fontSize=7.5, leading=9)
    body = styles["BodyText"].clone("body", fontSize=9, leading=11.5)
    head = styles["Heading2"].clone("head", fontSize=12, spaceBefore=8, spaceAfter=4)
    ink, rule, band = colors.HexColor("#2E3645"), colors.HexColor("#B2CDDF"), colors.HexColor("#EAF1F1")

    def cell(value) -> Paragraph:
        return Paragraph(escape("" if value is None else str(value)), small)

    def table(headings: list[str], rows: list[list], widths: list[float]) -> Table:
        t = Table([[Paragraph(f"<b>{escape(h)}</b>", small) for h in headings]] + [[cell(v) for v in r] for r in rows],
                  colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), band), ("TEXTCOLOR", (0, 0), (-1, -1), ink),
                               ("LINEBELOW", (0, 0), (-1, -1), 0.4, rule), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]))
        return t

    out = io.BytesIO()
    page = landscape(A4)
    doc = SimpleDocTemplate(out, pagesize=page, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm,
                            bottomMargin=12 * mm, title=f"Client report: {report['scope']}", author="Ovulite")
    width = page[0] - 24 * mm
    story = [Paragraph(f"Client report: {escape(report['scope'])}", styles["Title"]),
             Paragraph(escape(f"As of {report['as_of']}. Produced by {report['produced_by']} from the Ovulite records "
                              f"of {report['organization'] or 'this organization'}. Only this client's records are "
                              "included."), body)]

    story += [Paragraph("Order progress", head)]
    if report["progress"]:
        story.append(table(["Order", "Status", "Ordered", "Counts as delivered", "Delivered", "Pregnant, not counted",
                            "Still to deliver", "Awaiting", "Not pregnant 1st check", "Lost", "Lost to follow-up",
                            "Linked"],
                           [[p["order"], p["status"], p["ordered"], p["definition"] or "Not recorded",
                             "Not counted" if p["delivered"] is None else p["delivered"],
                             p["pregnant"] if p["delivered"] is None else "-",
                             "Not counted" if p["still_to_deliver"] is None else p["still_to_deliver"],
                             p["awaiting"], p["failed"], p["lost"], p["lost_to_follow_up"], p["linked"]]
                            for p in report["progress"]],
                           [w * width for w in (.1, .07, .06, .2, .07, .08, .07, .06, .09, .05, .08, .07)]))
        if any(p["delivered"] is None for p in report["progress"]):
            story.append(Paragraph("\"Not counted\": the order records no definition of a delivered pregnancy, so "
                                   "none is counted as delivered; a pregnancy recorded is shown as \"Pregnant, not "
                                   "counted\".", small))
    else:
        story.append(Paragraph("No order is recorded for this client.", body))

    story += [Paragraph(f"Transfers and inseminations ({report['transfers']} transfers, {report['inseminations']} "
                        "inseminations)", head)]
    if report["records"]:
        story.append(table(HEADINGS, [[r[k] for k in COLUMNS] for r in report["records"]],
                           [w * width for w in (.07, .07, .065, .08, .065, .06, .08, .045, .1, .1, .12, .07, .045)]))
    else:
        story.append(Paragraph("No transfer or insemination is recorded for this client.", body))

    story += [Paragraph(f"Embryos in storage ({len(report['embryos'])})", head)]
    if report["embryos"]:
        story.append(table(["Embryo", "Line", "Stage", "Grade", "Frozen on", "Storage ends", "Past its end", "Where"],
                           [[e[k] for k in EMBRYO_COLUMNS] for e in report["embryos"]],
                           [w * width for w in (.12, .1, .07, .07, .12, .12, .1, .3)]))
    else:
        story.append(Paragraph("No frozen embryo is recorded for this client.", body))

    story += [Paragraph(f"Handed over to the client ({len(report.get('handovers', []))})", head)]
    if report.get("handovers"):
        story.append(table(["Order", "Pregnancy", "Handed over on", "Note"],
                           [[h["order"], h["record"], h["on"], h["note"]] for h in report["handovers"]],
                           [w * width for w in (.15, .25, .15, .45)]))
    else:
        story.append(Paragraph("No confirmed pregnancy is recorded as handed over yet.", body))
    if report.get("discarded"):
        story += [Paragraph(f"Embryos discarded without storage ({len(report['discarded'])})", head)]
        story.append(table(["Order", "Line", "Embryo", "Reason"],
                           [[d["order"], d["order_line"], d["embryo"], d["reason"]] for d in report["discarded"]],
                           [w * width for w in (.15, .15, .2, .5)]))

    story += [Spacer(1, 4 * mm), Paragraph("Definitions", head)]
    story += [Paragraph(f"<b>{escape(term)}</b>: {escape(meaning)}", body) for term, meaning in report["definitions"]]

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(ink)
        canvas.drawString(12 * mm, 7 * mm, f"Ovulite client report: {report['scope']}. As of {report['as_of']}.")
        canvas.drawRightString(page[0] - 12 * mm, 7 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
