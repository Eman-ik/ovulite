"""Import the OVULITE_DATASETS CSVs into the existing schema.

The CSVs in ``OVULITE_DATASETS/`` are built from ``docs/dataset/ET Summary.ods``. This module maps them onto the
tables the application already has, in three steps:

* ``build_plan`` reads the CSVs and decides, record by record, which row each one becomes. A record the schema
  has no place for is held back with a reason rather than forced into a column that means something else.
* ``validate_plan`` checks the planned rows against the model metadata (required columns, lengths, types, CHECK
  lists, references between planned rows, unique keys) without a database.
* ``apply_plan`` writes the plan inside the caller's transaction. Every row is first looked up by its natural
  key, so a second import inserts nothing. Existing values are never overwritten: differences are reported, and
  only empty columns can be filled, on request.

The workbook leaves some questions open: sire names that may be one bull, clients that may be one client,
transfers pregnant at the first check and open at the second, client reports that disagree with the register.
None of these is merged or reclassified here. Each is carried into notes, case metadata and the report as a
review flag that stays open until the veterinary team settles it.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sqlalchemy import JSON, Boolean, CheckConstraint, Date, Integer, Numeric, String, UniqueConstraint, inspect
from sqlalchemy.orm import Session

from app.models import (
    CalvingRecord, CaseAudit, CaseMetadata, Client, ClientOrder, ClientOrderLine, InseminationCheck, InseminationCycle, InseminationTreatment, Donor, Embryo, ETTransfer, IntakeBatch, IVFBatch, Laboratory,
    OPUSession, OPUSessionDonor, PregnancyCheck, Protocol, ProtocolLog, RecipientEvaluation, Recipient, ReportedFigure, Sire,
    SynchronizationEnrollment, Technician, TransferProvenance,
)
from app.schemas.donor import DonorCreate
from app.schemas.embryo import EmbryoCreate
from app.schemas.et_transfer import ETTransferBase
from app.schemas.ivf_batch import IVFBatchBase
from app.schemas.laboratory import LaboratoryBase
from app.schemas.opu_session import OPUSessionBase
from app.schemas.recipient import RecipientCreate
from app.schemas.sire import SireCreate
from app.schemas.vet import CalvingRecordBase, PregnancyCheckCreate, RecipientEvaluationCreate
from app.services.audit import set_audit_actor

IMPORTER = "dataset-importer"
SOURCE_TYPE = "real_internal"
WORKBOOK = "ET Summary.ods"
AWAITING = "awaiting veterinary confirmation"
BATCH = "OVULITE_DATASETS"

# Insertion order, model, and the columns that find an existing row. A repeat import matches on these columns
# and inserts nothing; the plan is also checked for duplicates on them. Embryos have no natural key of their
# own and are found through the transfer that used them.
TABLES: list[tuple[str, type, tuple[str, ...]]] = [
    ("intake_batches", IntakeBatch, ("checksum",)),
    ("clients", Client, ("source_code",)),  # the dataset's id; the code CL-n is the server's (DEC-171)
    ("laboratories", Laboratory, ("name",)),
    ("technicians", Technician, ("name",)),
    ("protocols", Protocol, ("name",)),
    ("sires", Sire, ("name",)),
    ("donors", Donor, ("tag_id", "farm_location")),
    ("recipients", Recipient, ("tag_id", "laboratory_id")),
    ("client_orders", ClientOrder, ("code",)),
    ("client_order_lines", ClientOrderLine, ("code",)),
    # A session is found by its set of donors and its date (unique in the data), not by columns: a pooled session
    # has no single donor_id. See _Existing and validate_plan.
    ("opu_sessions", OPUSession, ()),
    ("opu_session_donors", OPUSessionDonor, ("opu_id", "donor_id")),
    ("ivf_batches", IVFBatch, ("opu_id", "ivf_date")),
    ("embryos", Embryo, ()),
    ("et_transfers", ETTransfer, ("et_number",)),
    ("transfer_provenance", TransferProvenance, ("transfer_id",)),
    ("case_metadata", CaseMetadata, ("transfer_id",)),
    ("pregnancy_checks", PregnancyCheck, ("transfer_id", "check_date")),
    ("calving_records", CalvingRecord, ("transfer_id",)),
    ("recipient_evaluations", RecipientEvaluation, ("recipient_id", "evaluation_date")),
    ("synchronization_enrollments", SynchronizationEnrollment, ("recipient_id", "start_date")),
    ("protocol_logs", ProtocolLog, ("enrollment_id", "step_date", "step_name")),
    ("insemination_cycles", InseminationCycle, ("code",)),
    ("insemination_treatments", InseminationTreatment, ("cycle_id", "step")),
    ("insemination_checks", InseminationCheck, ("cycle_id", "check_date")),
    ("reported_figures", ReportedFigure, ("source_key",)),
]
MODELS = {table: model for table, model, _ in TABLES}

# Free-text columns written by the importer. They differ on rows that came from elsewhere, which is expected,
# so they are filled when empty but never reported as conflicts.
ANNOTATION_COLUMNS = {"notes", "description"}
# Links a later migration added (023): the dataset is their only source, so a row already in the database gets them
# when they are empty, without --fill-missing. A link that differs is still a conflict.
# Required columns a flush listener fills: a client's code CL-n (app/services/client_codes.py, DEC-171).
GIVEN_ON_FLUSH = {("clients", "code")}
LINKS_ADDED_LATER = {"et_transfers": {"client_id", "order_line_id"}, "laboratories": {"client_id"}}
# Columns that record the import itself rather than the animal, so a difference is not a conflict.
NOT_COMPARED = {"intake_batches": None, "case_metadata": {"version", "updated_by"}}

MAPPING = {
    "intake_batches": "One row per distinct set of CSVs (manifest checksum); raw_csv holds the manifest.",
    "clients": "clients.csv, names as recorded (migration 023). Clients that may be another client stay separate rows.",
    "laboratories": "farms.csv. DayZee Farms is the laboratory; every other farm is a Farm site; client_id is the "
                    "client that owns it (clients.csv).",
    "technicians": "ET technicians (embryo_transfers.et_technician) and the OPU technician of lab sessions.",
    "protocols": "embryo_transfers.protocol, names as recorded.",
    "sires": "sires.csv, names as recorded. Possible duplicates are noted, never merged.",
    "donors": "donors.csv. A lab donor's farm is its farm_location (migration 045); the tag is as written.",
    "recipients": "recipients.csv; laboratory_id is the farm site.",
    "opu_sessions": "opu_sessions.csv, sessions with a date, single-donor and pooled (migration 021, DEC-94).",
    "opu_session_donors": "opu_session_donors.csv, the donors of each pooled session in the order recorded; a "
                          "single-donor session gets its row from the session.",
    "ivf_batches": "ivf_lab_batches.csv, for lab sessions imported above.",
    "embryos": "embryos.csv, one per transfer; status Transferred.",
    "et_transfers": "embryo_transfers.csv. pc1/pc2 keep the recorded words (Open = not pregnant).",
    "transfer_provenance": "Workbook row of each transfer (ET Data sheet).",
    "case_metadata": "Values with no column, as recorded, plus review flags.",
    "pregnancy_checks": "Dated first and second checks. A recorded abortion at the second check is 'Lost'.",
    "calving_records": "Losses (outcome Abortion) and calvings the register records; without a date when it gives none "
                       "(date_basis not_recorded, migration 022). No date is estimated.",
    "recipient_evaluations": "CL checks from recipient_treatment_cycles.csv.",
    "synchronization_enrollments": "Treatment cycles linked to a transfer; protocol from that transfer.",
    "protocol_logs": "recipient_treatments.csv steps of the enrolled cycles.",
    "client_orders": "client_orders.csv (migration 025). The state is the sheet's (Completed, New Order, otherwise In "
                     "progress), its words kept; the sheet's figures are reported, never progress.",
    "client_order_lines": "client_order_lines.csv: pairings and single ordered pregnancies; a transfer the line names "
                          "links to it (et_transfers.order_line_id).",
    "insemination_cycles": "ai_records.csv (migration 024). Decision Inseminated only where an insemination is "
                           "recorded, otherwise Not recorded; the cycles the owner removed are held back.",
    "insemination_treatments": "ai_treatments.csv, the protocol steps of the cycles imported.",
    "insemination_checks": "The pregnancy result of a cycle, where recorded (Open = not pregnant); no date is estimated.",
    "reported_figures": "client_pregnancy_reports.csv and reported_summaries.csv (migration 046, FR2.50): each line "
                        "and figure as the client report or summary sheet wrote it, with its client and the "
                        "transfer it describes; never counted.",
}

NOT_IMPORTED = {
    "animals.csv": "Index of donors and recipients; both are imported from their own files.",
    "pregnancy_followups.csv": "Its checks, losses and calvings are imported from the transfer columns.",
}

PC_RESULTS = ("Pregnant", "Open", "Recheck")
# The register's calving words and the outcome each is stored as (migration 022).
CALVING_WORDS = {"Calved": "Live Birth", "Stillbirth": "Stillbirth"}
SEMEN_TYPES = {"Conventional": "Conventional", "Sexed": "Sexed", "Sexed (female)": "Sexed"}


@dataclass(frozen=True)
class Ref:
    """A foreign key to another planned row; becomes that row's primary key when the plan is applied."""

    table: str
    key: str


@dataclass
class PlannedRow:
    key: str
    values: dict[str, Any]
    source: str = ""


@dataclass
class ImportPlan:
    dataset_dir: Path
    rows: dict[str, list[PlannedRow]] = field(default_factory=lambda: defaultdict(list))
    held_back: list[dict] = field(default_factory=list)
    flags: list[dict] = field(default_factory=list)
    notes: list[dict] = field(default_factory=list)
    manifest: list[dict] = field(default_factory=list)
    workbook_sha256: str | None = None
    transfer_rows: dict[str, int] = field(default_factory=dict)
    batches_of: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    # The order line a transfer serves (client_order_lines.csv names the transfer), planned before the transfers.
    line_of_transfer: dict[str, str] = field(default_factory=dict)
    _index: dict[str, dict[str, PlannedRow]] = field(default_factory=lambda: defaultdict(dict))

    def add(self, table: str, key: str, values: dict, source: str = "") -> PlannedRow:
        row = PlannedRow(key, values, source)
        self.rows[table].append(row)
        self._index[table][key] = row
        return row

    def get(self, table: str, key: str | None) -> PlannedRow | None:
        return self._index[table].get(key) if key else None

    def ref(self, table: str, key: str | None) -> Ref | None:
        return Ref(table, key) if self.get(table, key) else None

    def hold(self, dataset: str, record_id: str, reason: str, records: int = 1) -> None:
        self.held_back.append({"dataset": dataset, "record_id": record_id, "reason": reason, "records": records})

    def flag(self, kind: str, record_id: str, detail: str) -> None:
        self.flags.append({"kind": kind, "record_id": record_id, "detail": detail, "status": AWAITING})

    def note(self, dataset: str, record_id: str, message: str) -> None:
        self.notes.append({"dataset": dataset, "record_id": record_id, "message": message})


# ── Parsing ───────────────────────────────────────────────────────────────────

def _text(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def _int(value: str | None) -> int | None:
    value = _text(value)
    return int(value) if value and re.fullmatch(r"-?\d+", value) else None


def _dec(value: str | None) -> Decimal | None:
    value = _text(value)
    if value is None:
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def _date(value: str | None) -> date | None:
    value = _text(value)
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _yes_no(value: str | None) -> bool | None:
    return {"Yes": True, "No": False}.get(_text(value) or "")


def _sentence(*parts: str | None) -> str | None:
    text = " ".join(p.strip() for p in parts if p and p.strip())
    return text or None


def _load(dataset_dir: Path, name: str) -> list[dict[str, str]]:
    path = dataset_dir / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ── Plan ──────────────────────────────────────────────────────────────────────

def build_plan(dataset_dir: Path | str) -> ImportPlan:
    dataset_dir = Path(dataset_dir)
    plan = ImportPlan(dataset_dir=dataset_dir)
    load = lambda name: _load(dataset_dir, name)  # noqa: E731

    for path in sorted(dataset_dir.glob("*.csv")):
        plan.manifest.append({"file": path.name, "rows": len(load(path.name)), "sha256": _sha256(path)})
    workbook = dataset_dir.parent / "docs" / "dataset" / WORKBOOK
    plan.workbook_sha256 = _sha256(workbook) if workbook.exists() else None

    sources = {(r["dataset"], r["record_id"]): (r["workbook_sheet"], int(r["workbook_row"]))
               for r in load("_audit/record_sources.csv") if r["workbook_row"].isdigit()}
    conflicts = load("_audit/recording_conflicts.csv")

    def where(dataset: str, record_id: str) -> str:
        sheet_row = sources.get((dataset, record_id))
        if sheet_row:
            return f"{WORKBOOK}, sheet '{sheet_row[0]}', row {sheet_row[1]}; dataset record {record_id}"
        return f"OVULITE_DATASETS/{dataset}.csv; dataset record {record_id}"

    _plan_batch(plan)
    farms = {f["farm_id"]: f for f in load("farms.csv")}
    _plan_reference_data(plan, farms, load)
    _plan_animals(plan, farms, load, conflicts)
    _plan_lab(plan, farms, load, where)
    _plan_orders(plan, load)
    _plan_transfers(plan, farms, load, sources, conflicts, where)
    _plan_cycles(plan, load, where)
    _plan_inseminations(plan, load)
    _plan_held_back_datasets(plan, load, conflicts)
    _plan_reported_figures(plan, load)
    return plan


def _plan_batch(plan: ImportPlan) -> None:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["file", "rows", "sha256"])
    for item in plan.manifest:
        writer.writerow([item["file"], item["rows"], item["sha256"]])
    writer.writerow([f"source workbook {WORKBOOK}", "", plan.workbook_sha256 or "not available"])
    manifest = out.getvalue()
    checksum = hashlib.sha256(manifest.encode("utf-8")).hexdigest()
    plan.add("intake_batches", BATCH, {
        "batch_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"ovulite-datasets:{checksum}")),
        "filename": "OVULITE_DATASETS (manifest of the imported CSVs)",
        "raw_csv": manifest,
        "checksum": checksum,
        "source_type": SOURCE_TYPE,
        "source_reference": (f"docs/dataset/{WORKBOOK} (sha256 {plan.workbook_sha256 or 'not available'}), "
                             "converted to OVULITE_DATASETS/. Transfer source_row is the row on the workbook's "
                             "'ET Data' sheet."),
        "mapping": dict(MAPPING),
        "report": {"total": 0, "accepted": 0, "rejected": 0, "duplicate": 0, "incomplete": 0, "rows": []},
        "status": "committed",
        "created_by": IMPORTER,
    }, "manifest")


def _plan_reference_data(plan: ImportPlan, farms: dict, load) -> None:
    owner_of = {}
    for c in load("clients.csv"):
        plan.add("clients", c["client_id"], {
            "source_code": c["client_id"],
            "name": c["client_name"],
            "also_recorded_as": _text(c["also_recorded_as"]),
            "notes": _sentence(c["notes"], f"Dataset record {c['client_id']}."),
        }, "clients.csv")
        if c["farm_id"]:
            owner_of.setdefault(c["farm_id"], c["client_id"])
    for farm_id, f in farms.items():
        plan.add("laboratories", farm_id, {
            "name": f["farm_name"],
            "code": farm_id,
            "client_id": plan.ref("clients", owner_of.get(farm_id)),
            "site_type": "Laboratory" if farm_id == "DZF" else "Farm",
            "city": _text(f["location"]),
            "notes": _sentence(f"{f['farm_type']}." if f["farm_type"] else None,
                               f"Also recorded as: {f['also_recorded_as']}." if f["also_recorded_as"] else None,
                               f["notes"], f"Dataset record {farm_id}."),
        }, "farms.csv")

    transfers = load("embryo_transfers.csv")
    names = [t["et_technician"] for t in transfers] + [s["technician"] for s in load("opu_sessions.csv")]
    for name in sorted({n.strip() for n in names if n.strip()}):
        plan.add("technicians", name, {"name": name}, "embryo_transfers.csv / opu_sessions.csv")
    for name in sorted({t["protocol"].strip() for t in transfers if t["protocol"].strip()}):
        plan.add("protocols", name, {
            "name": name, "description": "Synchronisation protocol as written in the ET Summary transfer register.",
        }, "embryo_transfers.csv")

    for s in load("sires.csv"):
        used = {SEMEN_TYPES.get(v.strip()) for v in s["semen_types_used"].split(";") if v.strip()}
        if s["possibly_same_as"]:
            plan.flag("possible_duplicate_sire", s["sire_id"],
                      f"'{s['name']}' may be the same bull as {s['possibly_same_as']}. Not merged.")
        plan.add("sires", s["sire_id"], {
            "name": s["name"],
            "breed": _text(s["breed"]),
            "birth_weight_epd": _dec(s["birth_weight_epd"]),
            "semen_type": used.pop() if len(used) == 1 and None not in used else None,
            "notes": _sentence(
                f"Semen recorded as: {s['semen_types_used']}." if s["semen_types_used"] else None,
                f"Possibly the same bull as {s['possibly_same_as']}; kept separate, {AWAITING}."
                if s["possibly_same_as"] else None,
                f"Dataset record {s['sire_id']}."),
        }, "sires.csv")


def _plan_animals(plan: ImportPlan, farms: dict, load, conflicts: list[dict]) -> None:
    conflict_notes = defaultdict(list)
    for c in conflicts:
        if c["record_id"].startswith(("REC-", "DON-")):
            conflict_notes[c["record_id"]].append(
                f"{c['topic']}: {c['first_recording']}"
                + (f" / {c['second_recording']}" if c["second_recording"] else "") + f" ({c['note']}).")
            kind = "donor_code_not_one_to_one" if c["record_id"].startswith("DON-") else "recorded_differently"
            plan.flag(kind, c["record_id"], conflict_notes[c["record_id"]][-1])

    for d in load("donors.csv"):
        farm = farms.get(d["farm_id"])
        # Lab reports reuse tags across farms (600 is at two): the farm keeps the animals apart, and the tag stays as
        # written (SRS FR2.1, FR2.31; migration 045 split the tags this importer used to write as "600 (Farm)").
        plan.add("donors", d["donor_id"], {
            "tag_id": d["tag"],
            "farm_location": farm["farm_name"] if farm else None,
            "breed": _text(d["breed"]),
            "birth_weight_epd": _dec(d["birth_weight_epd"]),
            "notes": _sentence(
                f"Recorded as tag '{d['tag']}' on the {farm['farm_name']} OPU report." if farm else None,
                f"Source: {d['record_basis']}." if d["record_basis"] else None,
                f"Also recorded as: {d['also_recorded_as']}." if d["also_recorded_as"] else None,
                *conflict_notes.get(d["donor_id"], []), f"Dataset record {d['donor_id']}."),
        }, "donors.csv")

    for r in load("recipients.csv"):
        farm = farms.get(r["farm_id"])
        cow_or_heifer = r["cow_or_heifer"] if r["cow_or_heifer"] in ("Cow", "Heifer") else None
        plan.add("recipients", r["recipient_id"], {
            "tag_id": r["tag"],
            "laboratory_id": plan.ref("laboratories", r["farm_id"]),
            "farm_location": farm["farm_name"] if farm else None,
            "cow_or_heifer": cow_or_heifer,
            "breed": _text(r["breed"]),
            "notes": _sentence(
                f"Cow/heifer recorded as '{r['cow_or_heifer']}'." if r["cow_or_heifer"] and not cow_or_heifer else None,
                r["notes"], *conflict_notes.get(r["recipient_id"], []), f"Dataset record {r['recipient_id']}."),
        }, "recipients.csv")


def _plan_lab(plan: ImportPlan, farms: dict, load, where) -> None:
    donors_of = defaultdict(list)
    for link in load("opu_session_donors.csv"):
        donors_of[link["opu_session_id"]].append((link["donor_id"], _text(link["donor_tag"])))
    for s in load("opu_sessions.csv"):
        sid, donors = s["opu_session_id"], donors_of.get(s["opu_session_id"], [])
        if not _date(s["opu_date"]):
            plan.hold("opu_sessions", sid, "No OPU date recorded; opu_sessions.opu_date is required.")
            continue
        if not donors:
            plan.hold("opu_sessions", sid, "No donor recorded.")
            continue
        pooled = len(donors) > 1
        farm = farms.get(s["farm_id"])
        plan.add("opu_sessions", sid, {
            # A pooled session has no single donor: its donors are planned in opu_session_donors below (DEC-94).
            "donor_id": None if pooled else plan.ref("donors", donors[0][0]),
            "opu_date": _date(s["opu_date"]),
            "technician_id": plan.ref("technicians", _text(s["technician"])),
            "farm_location": farm["farm_name"] if farm else None,
            "laboratory_id": plan.ref("laboratories", s["farm_id"]),
            "oocytes_recovered": _int(s["oocytes_retrieved"]),
            "notes": _sentence(f"{s['record_basis']}.",
                               f"Pooled session of {len(donors)} donors, recorded as {s['donor_tags_as_recorded']}; "
                               "its totals are the whole session's." if pooled else None,
                               f"Lab session number {s['lab_session_number']}." if s["lab_session_number"] else None,
                               "Oocyte counts were not recorded." if not s["oocytes_retrieved"] else None,
                               f"Source: {where('opu_sessions', sid)}."),
        }, where("opu_sessions", sid))
        if pooled:
            for position, (donor, tag) in enumerate(donors, start=1):
                plan.add("opu_session_donors", f"{sid}#{position}", {
                    "opu_id": Ref("opu_sessions", sid),
                    "donor_id": plan.ref("donors", donor),
                    "position": position,
                    "donor_tag_as_recorded": tag or None,
                }, "opu_session_donors.csv")

    for b in load("ivf_lab_batches.csv"):
        bid, sid = b["ivf_batch_id"], b["opu_session_id"]
        if not plan.get("opu_sessions", sid):
            plan.hold("ivf_lab_batches", bid, f"Its OPU session {sid} is held back.")
            continue
        recorded = [f"{label} {b[col]}" for col, label in (
            ("oocytes_retrieved", "oocytes retrieved"), ("oocytes_in_maturation", "in maturation"),
            ("cleavage_rate", "cleavage rate"), ("embryos_day6", "day-6 embryos"), ("embryos_day7", "day-7"),
            ("embryos_day8", "day-8"), ("embryos_preserved", "preserved"), ("a_grade_embryos", "A-grade"),
            ("embryos_discarded_second_column", "discarded (second column)"),
            ("embryos_unlabelled_column", "unlabelled column"), ("unlabelled_value_column_h", "column H"))
            if b[col]]
        plan.batches_of[sid].append(bid)
        plan.add("ivf_batches", bid, {
            "opu_id": Ref("opu_sessions", sid),
            "sire_id": plan.ref("sires", b["sire_id"]),
            "ivf_date": _date(b["batch_date"]),
            "oocytes_used": _int(b["oocytes_in_culture"]) if b["oocytes_in_culture"] else _int(b["oocytes_retrieved"]),
            "cleaved_embryos": _int(b["cleaved"]),
            "blastocysts": _int(b["total_embryos"]),
            "degenerated_embryos": _int(b["embryos_discarded"]),
            "semen_type": SEMEN_TYPES.get(b["semen_type"]),
            "notes": _sentence(
                "blastocysts holds the report's total embryos; the stage is not stated." if b["total_embryos"] else None,
                f"Embryologist code {b['embryologist_code']}." if b["embryologist_code"] else None,
                f"Also recorded: {', '.join(recorded)}." if recorded else None,
                f"Dataset record {bid}."),
        }, "ivf_lab_batches.csv")


def _plan_transfers(plan: ImportPlan, farms: dict, load, sources: dict, conflicts: list[dict], where) -> None:
    embryos = {e["transfer_id"]: e for e in load("embryos.csv")}
    clients = {c["client_id"]: c for c in load("clients.csv")}
    ambiguous = {cid for cid, c in clients.items()
                 if re.search(r"may be|does not say|two clients|as recorded", f"{c['client_name']} {c['notes']}", re.I)}
    for cid in sorted(ambiguous):
        plan.flag("ambiguous_client", cid, f"'{clients[cid]['client_name']}': {clients[cid]['notes']} Not merged.")

    report_lines = defaultdict(list)
    for line in load("client_pregnancy_reports.csv"):
        if line["matches_transfer_record"] == "Differs":
            report_lines[line["transfer_id"]].append(line)
            plan.flag("client_report_differs", f"{line['report_line_id']} / {line['transfer_id']}",
                      f"{line['report']}: {line['differences']}. The register value is imported.")
    transfer_conflicts = defaultdict(list)
    for c in conflicts:
        ids = re.findall(r"ET-\d{4}", c["record_id"])
        if ids and c["topic"] != "Client report vs transfer register":
            for tid in ids:
                transfer_conflicts[tid].append(c)
            plan.flag("recorded_differently", c["record_id"],
                      f"{c['topic']}: {c['first_recording']} / {c['second_recording']} ({c['note']}).")

    cycles = load("recipient_treatment_cycles.csv")
    log_abort = {c["transfer_id"]: c for c in cycles if c["abort_date"] and c["transfer_id"]}

    for t in load("embryo_transfers.csv"):
        tid = t["transfer_id"]
        e = embryos.get(tid, {})
        sheet_row = sources.get(("embryo_transfers", tid))
        et_date = _date(t["et_date"])
        if sheet_row:
            plan.transfer_rows[tid] = sheet_row[1]
        if not et_date or not _int(t["et_number"]):
            plan.hold("embryo_transfers", tid, "No ET date or ET number; both are required.")
            continue
        if not plan.get("recipients", t["recipient_id"]):
            plan.hold("embryo_transfers", tid, f"Recipient {t['recipient_id']} is not in recipients.csv.")
            continue

        review = []
        if t["followup_conflict"]:
            review.append({"kind": "pc1_pregnant_pc2_open", "status": AWAITING,
                           "detail": f"{t['followup_conflict']}. Not classified as a pregnancy loss."})
            plan.flag("pc1_pregnant_pc2_open", tid, t["followup_conflict"])
        if t["client_id"] in ambiguous:
            review.append({"kind": "ambiguous_client", "status": AWAITING,
                           "detail": f"Client recorded as '{t['client_as_recorded']}' ({clients[t['client_id']]['notes']})"})
        for line in report_lines.get(tid, []):
            review.append({"kind": "client_report_differs", "status": AWAITING,
                           "detail": f"{line['report']} line {line['line_number']}: {line['differences']}"})
        for c in transfer_conflicts.get(tid, []):
            review.append({"kind": "recorded_differently", "status": AWAITING,
                           "detail": f"{c['topic']}: {c['first_recording']} / {c['second_recording']} ({c['note']})"})

        stage = _int(t["embryo_stage"])
        if t["embryo_stage"] and stage is None:
            review.append({"kind": "embryo_stage_two_values", "status": AWAITING,
                           "detail": f"Embryo stage recorded as '{t['embryo_stage']}'; embryos.stage left empty."})
        session = plan.get("opu_sessions", t["opu_session_id"])
        batches = plan.batches_of.get(t["opu_session_id"], [])
        ekey = e.get("embryo_id") or f"EMB-{tid}"
        plan.add("embryos", ekey, {
            "donor_id": plan.ref("donors", t["donor_id"]),
            "sire_id": plan.ref("sires", t["sire_id"]),
            "opu_id": Ref("opu_sessions", t["opu_session_id"]) if session else None,
            "ivf_batch_id": Ref("ivf_batches", batches[0]) if len(batches) == 1 else None,
            "opu_date": _date(t["opu_date"]),
            "stage": stage if stage and 1 <= stage <= 9 else None,
            "grade": _int(t["embryo_grade"]),
            "fresh_or_frozen": t["embryo_type"] if t["embryo_type"] in ("Fresh", "Frozen") else None,
            "cane_number": _text(t["cane_number"]),
            "freezing_date": _date(t["freezing_date"]),
            "status": "Transferred",
            "notes": _sentence(
                f"{e['identity_basis']}." if e.get("identity_basis") else None,
                f"Stage recorded as '{t['embryo_stage']}'." if t["embryo_stage"] and stage is None else None,
                f"OPU session {t['opu_session_id']} is held back (pooled or undated)."
                if t["opu_session_id"] and not session else None,
                f"Culture media: {t['culture_media']}." if t["culture_media"] else None,
                f"Dataset record {ekey}."),
        }, where("embryo_transfers", tid))

        farm = farms.get(t["farm_id"])
        pc1 = t["pc1_result_recorded"]
        pc2 = t["pc2_result_recorded"]
        plan.add("et_transfers", tid, {
            "et_number": int(t["et_number"]),
            "lab": _text(t["laboratory"]),
            "satellite": _text(t["satellite"]),
            "customer_id": _text(t["customer"]),
            "client_id": plan.ref("clients", _text(t["client_id"])),
            "order_line_id": plan.ref("client_order_lines", plan.line_of_transfer.get(tid)),
            "et_date": et_date,
            "farm_location": farm["farm_name"] if farm else None,
            "laboratory_id": plan.ref("laboratories", t["farm_id"]),
            "recipient_id": Ref("recipients", t["recipient_id"]),
            "bc_score": _dec(t["body_condition_score"]),
            "cl_side": t["cl_side"] if t["cl_side"] in ("Left", "Right") else None,
            "cl_measure_mm": _dec(t["cl_size_mm"]),
            "protocol_id": plan.ref("protocols", _text(t["protocol"])),
            # The workbook marks observed heat with "Yes" and leaves the cell blank otherwise: the owner ruled
            # on 12 November 2026 that blank means No (DEC-90).
            "heat_observed": _yes_no(t["heat_observed"]) is True,
            "heat_day": _int(t["heat_day"]),
            "embryo_id": Ref("embryos", ekey),
            "technician_id": plan.ref("technicians", _text(t["et_technician"])),
            "assistant_name": _text(t["et_assistant"]),
            "pc1_date": _date(t["pc1_date"]),
            "pc1_result": pc1 if pc1 in PC_RESULTS else None,
            "pc2_date": _date(t["pc2_date"]),
            # Calved, Stillbirth and abortion text are outcomes, not check results. They stay in case metadata.
            "pc2_result": pc2 if pc2 in ("Pregnant", "Open") else None,
            "days_in_pregnancy": _int(t["days_in_pregnancy"]),
        }, where("embryo_transfers", tid))

        plan.add("transfer_provenance", tid, {
            "transfer_id": Ref("et_transfers", tid), "batch_id": Ref("intake_batches", BATCH),
            "source_row": sheet_row[1] if sheet_row else 0, "source_type": SOURCE_TYPE,
        }, where("embryo_transfers", tid))

        loss_date = _plan_outcomes(plan, t, et_date, log_abort.get(tid), review)
        data = {
            "dataset_record": tid,
            "source": {"workbook": WORKBOOK, "sheet": sheet_row[0] if sheet_row else None,
                       "row": sheet_row[1] if sheet_row else None, "workbook_sha256": plan.workbook_sha256},
            **{k: t[k] or None for k in (
                "et_number", "et_date", "synchronisation_date", "client_id", "client_as_recorded", "customer",
                "farm_id", "recipient_tag", "recipient_breed", "cow_or_heifer", "weight_kg", "cl_size_mm", "donor_tag",
                "donor_breed", "sire_name", "sire_breed", "semen_type", "embryo_stage", "embryo_grade",
                "embryo_type", "culture_media", "opu_session_id", "opu_date", "pc1_date", "pc1_result_recorded",
                "pregnancy_status", "pc2_date", "pc2_result_recorded", "pc2_status", "pregnancy_loss",
                "pregnancy_loss_recorded", "calving_outcome", "latest_status", "days_in_pregnancy",
                "expected_calving_date")},
            "pregnancy_loss_date": loss_date.isoformat() if loss_date else None,
            "review_flags": review,
        }
        plan.add("case_metadata", tid, {
            "transfer_id": Ref("et_transfers", tid), "data": data, "source_type": SOURCE_TYPE,
            "source_reference": where("embryo_transfers", tid), "version": 1, "updated_by": IMPORTER,
        }, where("embryo_transfers", tid))


def _plan_outcomes(plan: ImportPlan, t: dict, et_date: date, log_cycle: dict | None, review: list) -> date | None:
    """Pregnancy checks and dated losses for one transfer. Returns the loss date when one was recorded."""
    tid = t["transfer_id"]
    checks = []
    pc1_date, pc2_date = _date(t["pc1_date"]), _date(t["pc2_date"])
    if pc1_date and t["pc1_result_recorded"] in PC_RESULTS:
        checks.append(("PC1", pc1_date, t["pc1_result_recorded"], "First pregnancy check."))
    elif pc1_date:
        plan.note("pregnancy_checks", f"{tid}-PC1", "First check dated but no result recorded; no check row.")
    pc2 = t["pc2_result_recorded"]
    lost = t["pregnancy_loss"] == "Yes"
    if pc2_date and pc2 in ("Pregnant", "Open"):
        note = "Second pregnancy check."
        if t["followup_conflict"]:
            note += (" Pregnant at the first check and not pregnant at this one; not classified as a pregnancy "
                     f"loss, {AWAITING}.")
        checks.append(("PC2", pc2_date, pc2, note))
    elif pc2_date and lost and pc2:
        checks.append(("PC2", pc2_date, "Lost", f"Second pregnancy check recorded '{pc2}'."))
    elif pc2_date:
        plan.note("pregnancy_checks", f"{tid}-PC2", f"Second check dated with result '{pc2}'; no check row."
                  if pc2 else "Second check dated but no result recorded; no check row.")
    for label, when, result, note in checks:
        if label == "PC2" and checks[0][0] == "PC1" and checks[0][1] == when:
            plan.hold("pregnancy_checks", f"{tid}-PC2", "Same date as the first check; one check per date is allowed.")
            continue
        if when < et_date:
            note += " Check date is before the ET date as recorded."
        plan.add("pregnancy_checks", f"{tid}-{label}", {
            "transfer_id": Ref("et_transfers", tid), "check_date": when,
            "days_post_transfer": (when - et_date).days if when >= et_date else None,
            "result": result, "notes": _sentence(note, f"Dataset record {tid}."),
        }, tid)

    # A loss becomes a calving record only when the register records the loss and its date is written down.
    # A treatment-log abort date the register does not support is a review flag, not an outcome.
    loss_date = None
    match = re.search(r"Abort (\d{1,2})/(\d{1,2})/(\d{4})", t["pregnancy_loss_recorded"])
    if lost and match and int(match.group(2)) > 12:
        loss_date = date(int(match.group(3)), int(match.group(1)), int(match.group(2)))
    if log_cycle:
        log_date = _date(log_cycle["abort_date"])
        if lost and loss_date is None:
            loss_date = log_date
        elif not lost or (loss_date and log_date != loss_date):
            review.append({"kind": "abort_date_not_in_register", "status": AWAITING,
                           "detail": f"Treatment log {log_cycle['cycle_id']} records an abort on "
                                     f"{log_cycle['abort_date']}; the register records "
                                     f"{'a loss on ' + loss_date.isoformat() if loss_date else 'no loss'}. "
                                     "No calving record was made."})
    if loss_date:
        plan.add("calving_records", tid, {
            "transfer_id": Ref("et_transfers", tid), "calving_date": loss_date, "outcome": "Abortion",
            "recorded_as": t["pregnancy_loss_recorded"][:200] or None,
            "notes": _sentence(f"Recorded as '{t['pregnancy_loss_recorded']}'.", f"Dataset record {tid}."),
        }, tid)
    elif lost:
        # Migration 022: a loss the register gives only as an age ("Abort 152 days") is stored with no date. None is
        # estimated: the owner could not say what the number counts from (DEC-94).
        found = ("also recorded as a dated 'Lost' second check"
                 if pc2_date and pc2 and pc2 not in ("Pregnant", "Open")
                 else f"written in the status column only (second check recorded '{pc2 or 'nothing'}')")
        plan.add("calving_records", tid, {
            "transfer_id": Ref("et_transfers", tid), "calving_date": None, "date_basis": "not_recorded",
            "outcome": "Abortion", "recorded_as": t["pregnancy_loss_recorded"][:200] or None,
            "notes": _sentence(f"Pregnancy loss with no date recorded, {found}.", f"Dataset record {tid}."),
        }, tid)
    elif t["calving_outcome"] in CALVING_WORDS:
        plan.add("calving_records", tid, {
            "transfer_id": Ref("et_transfers", tid), "calving_date": None, "date_basis": "not_recorded",
            "outcome": CALVING_WORDS[t["calving_outcome"]], "recorded_as": t["calving_outcome"],
            "notes": _sentence("Calving recorded with no date.", f"Dataset record {tid}."),
        }, tid)
    elif t["calving_outcome"]:
        plan.note("calving_records", tid, f"Outcome '{t['calving_outcome']}' is not a known calving outcome; kept "
                                          "in case metadata.")
    return loss_date


def _plan_cycles(plan: ImportPlan, load, where) -> None:
    seen: dict[str, dict[tuple, str]] = defaultdict(dict)

    def unique(table: str, key: tuple, record_id: str, dataset: str) -> bool:
        first = seen[table].setdefault(key, record_id)
        if first != record_id:
            plan.hold(dataset, record_id, f"Same {table.replace('_', ' ')} key as {first}; kept once.")
            return False
        return True

    enrolled = {}
    for c in load("recipient_treatment_cycles.csv"):
        cid, tid = c["cycle_id"], c["transfer_id"]
        recipient = plan.ref("recipients", c["recipient_id"])
        transfer = plan.get("et_transfers", tid)
        if c["transfer_link_note"]:
            plan.flag("treatment_cycle_unlinked", cid, c["transfer_link_note"])
        if recipient is None:
            plan.hold("recipient_treatment_cycles", cid, f"Recipient {c['recipient_id']} is not planned.")
            continue
        recorded = [f"{label} '{c[col]}'" for col, label in (
            ("cl_present", "CL present"), ("cl_side", "CL side"), ("cl_size_mm", "CL size")) if c[col]]
        check = _date(c["cl_check_date"])
        if check and unique("recipient_evaluations", (c["recipient_id"], check), cid, "recipient_treatment_cycles"):
            plan.add("recipient_evaluations", cid, {
                "recipient_id": recipient, "evaluation_date": check,
                "cl_present": _yes_no(c["cl_present"]),
                "cl_side": c["cl_side"] if c["cl_side"] in ("Left", "Right") else None,
                "cl_diameter_mm": _dec(c["cl_size_mm"]) if _dec(c["cl_size_mm"]) is not None
                and _dec(c["cl_size_mm"]) < 1000 else None,
                "transfer_id": Ref("et_transfers", tid) if transfer else None,
                "notes": _sentence("CL check from the recipient treatment log.",
                                   f"Recorded as {', '.join(recorded)}." if recorded else None,
                                   f"Ovarian status at start: {c['ovarian_status_at_start']}."
                                   if c["ovarian_status_at_start"] else None,
                                   f"Source: {where('recipient_treatment_cycles', cid)}."),
            }, where("recipient_treatment_cycles", cid))

        protocol = transfer.values.get("protocol_id") if transfer else None
        start = _date(c["start_date"])
        if not transfer:
            plan.hold("synchronization_enrollments", cid,
                      "Not linked to a transfer, so its protocol is unknown (protocol_id is required).")
        elif protocol is None or start is None:
            plan.hold("synchronization_enrollments", cid, "Linked transfer has no protocol, or the cycle has no "
                                                         "start date; both are required.")
        elif unique("synchronization_enrollments", (c["recipient_id"], start), cid, "recipient_treatment_cycles"):
            enrolled[cid] = (tid, protocol)
            plan.add("synchronization_enrollments", cid, {
                "recipient_id": recipient, "protocol_id": protocol, "start_date": start, "status": "Completed",
                # The cycle ended in its transfer (FR4.29, migration 035): a completed cycle records its outcome.
                "outcome": "Transferred", "transfer_id": Ref("et_transfers", tid),
                "notes": _sentence(f"Synchronisation group {c['synchronisation_group']}."
                                   if c["synchronisation_group"] else None,
                                   "Protocol taken from the linked transfer.",
                                   f"Source: {where('recipient_treatment_cycles', cid)}."),
            }, where("recipient_treatment_cycles", cid))

    for s in load("recipient_treatments.csv"):
        sid, cid = s["treatment_id"], s["cycle_id"]
        if cid not in enrolled:
            plan.hold("recipient_treatments", sid, f"Cycle {cid} is not enrolled (see synchronization_enrollments).")
            continue
        when, name = _date(s["treatment_date"]), s["treatment"].strip()[:100]
        if not unique("protocol_logs", (cid, when, name), sid, "recipient_treatments"):
            continue
        tid, protocol = enrolled[cid]
        plan.add("protocol_logs", sid, {
            "transfer_id": Ref("et_transfers", tid), "protocol_id": protocol,
            "enrollment_id": Ref("synchronization_enrollments", cid), "step_name": name, "step_date": when,
            "notes": f"Step {s['step']} on the recipient treatment log. Dataset record {sid}.",
        }, cid)


# The owner's answer in the vet-question session of 15 November 2026 (DEC-96): these cycles name an insemination step
# but no technician, sire or result, and no other record of the same cow that day gives them; "otherwise remove it".
# AI-001 records a result with no insemination. Their source rows stay in OVULITE_DATASETS.
OWNER_REMOVED_AI = {
    *(f"AI-0{n}" for n in ("21", "22", "23", "24", "25", "26", "27", "39", "41", "42", "43", "44", "47", "48", "51",
                           "52", "53", "56")),
    "AI-001",
}
OWNER_REMOVED_REASON = ("Removed on the owner's answer (DEC-96, 15 November 2026): no technician, sire or result, and no "
                        "other record of the same cow that day.")


ORDER_STATES_RECORDED = {"Completed": "Completed", "New Order": "New"}


def _plan_orders(plan: ImportPlan, load) -> None:
    """client_orders.csv and client_order_lines.csv (migration 025, SRS FR2.53 to FR2.59)."""
    for o in load("client_orders.csv"):
        oid = o["order_id"]
        plan.add("client_orders", oid, {
            "code": oid,
            "client_id": plan.ref("clients", o["client_id"]),
            "pregnancies_ordered": _int(o["pregnancies_required"]),
            "status": ORDER_STATES_RECORDED.get(o["status_notes"].strip(), "In progress"),
            "status_recorded": _text(o["status_notes"]),
            "terms_recorded": _text(o["order_terms_recorded"]),
            "summary_line": _int(o["summary_line"]),
            "reported_first_check": _int(o["first_pd_reported"]),
            "reported_second_check": _int(o["second_pd_reported"]),
            "reported_remaining": _int(o["remaining_reported"]),
            "notes": _sentence(f"Client as written on the Summary sheet: {o['client_name_recorded']}."
                               if o["client_name_recorded"] else None, f"Dataset record {oid}."),
            "source_reference": f"OVULITE_DATASETS/client_orders.csv; dataset record {oid}",
        }, "client_orders.csv")
    for line in load("client_order_lines.csv"):
        lid, kind = line["order_line_id"], line["line_type"]
        # Only where the sheet says which; an ordered pregnancy does not say how it is to be made.
        purpose = ("Insemination" if "insemination" in kind.lower() else "Embryo transfer" if "IVF" in kind else None)
        semen = line["semen_type"].strip()
        plan.add("client_order_lines", lid, {
            "code": lid,
            "order_id": Ref("client_orders", line["order_id"]),
            "line_number": _int(line["line_number"]),
            "line_type_recorded": _text(kind),
            "purpose": purpose,
            "dam_recorded": _text(line["dam_recorded"]),
            "sire_recorded": _text(line["sire_recorded"]),
            "semen_type": semen if semen in ("Conventional", "Sexed") else None,
            "quantity": _int(line["quantity"]),
            "status_recorded": _text(line["status_recorded"]),
            "reported_pregnancies": _int(line["pregnancies_reported"]),
            "reported_replacements": _int(line["replacements_reported"]),
            "reported_aborted": _int(line["aborted_reported"]),
            "reported_pending": _int(line["pending_reported"]),
            "reported_embryos_in_stock": _int(line["embryos_in_stock"]),
            "et_date_recorded": _date(line["et_date"]),
            "recipient_tag_recorded": _text(line["recipient_tag"]),
            "days_in_pregnancy_recorded": _int(line["days_in_pregnancy"]),
            "client_on_line": _text(line["client_on_line"]),
            "notes": _sentence(line["notes"], f"Dataset record {lid}."),
            "source_reference": f"OVULITE_DATASETS/client_order_lines.csv; dataset record {lid}",
        }, "client_order_lines.csv")
        if line["transfer_id"]:
            plan.line_of_transfer.setdefault(line["transfer_id"], lid)
        elif purpose != "Insemination":
            # SRS FR2.59 (Phase 7b, DEC-139): a line that records a transfer or reports pregnancies but names no
            # transfer cannot be linked to one. Its figures stay reported, never counted, and the question is filed.
            said = [f"recipient {line['recipient_tag'].strip()}" if line["recipient_tag"].strip() else None,
                    f"ET date {line['et_date'].strip()}" if line["et_date"].strip() else None,
                    f"{_int(line['pregnancies_reported'])} pregnancies reported"
                    if (_int(line["pregnancies_reported"]) or 0) > 0 else None]
            said = [s for s in said if s]
            if said:
                plan.flag("order_line_unlinked", lid, f"The line records {', '.join(said)} but names no transfer: it "
                          "cannot be linked, so its figures stay reported and are not counted.")


def _time(value: str) -> str | None:
    match = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", value.strip()) if value else None
    return f"{int(match.group(1)):02d}:{match.group(2)}" if match else None


def _decimal_or_none(value: str) -> Decimal | None:
    try:
        return Decimal(value.strip()) if value and value.strip() else None
    except ArithmeticError:
        return None


def _plan_inseminations(plan: ImportPlan, load) -> None:
    """ai_records.csv and ai_treatments.csv (migration 024, SRS FR4.30 to FR4.36). Never counted in transfer rates."""
    steps = defaultdict(list)
    for s in load("ai_treatments.csv"):
        steps[s["ai_record_id"]].append(s)
    for r in load("ai_records.csv"):
        rid = r["ai_record_id"]
        if rid in OWNER_REMOVED_AI:
            plan.hold("ai_records", rid, OWNER_REMOVED_REASON)
            if steps[rid]:
                plan.hold("ai_treatments", rid, OWNER_REMOVED_REASON, len(steps[rid]))
            continue
        when = _date(r["insemination_date"])
        inseminated = r["inseminated"] == "Yes" and when is not None
        technician = _text(r["technician"])
        technician_is_text = technician is not None and not re.search(r"\d+/\d+/\d{4}", technician)
        sire = _text(r["sire_recorded"])
        semen = ("Sexed" if sire and "sexed" in sire.lower()
                 else "Conventional" if sire and "conventional" in sire.lower() else None)
        finding = _text(r["follicle_status_recorded"])
        side = "Right" if finding and finding.startswith("RDF") else "Left" if finding and finding.startswith("LDF") else None
        plan.add("insemination_cycles", rid, {
            "code": rid,
            "animal_tag": r["animal_tag"],
            "client_id": plan.ref("clients", _text(r["client_id"])),
            "protocol_start_date": _date(r["protocol_start_date"]),
            "follicle_check_date": _date(r["follicle_check_date"]),
            "follicle_side": side,
            "follicle_size_mm": _decimal_or_none(r["follicle_size_mm"]),
            "follicle_finding_recorded": finding,
            "decision": "Inseminated" if inseminated else "Not recorded",
            "insemination_date": when if inseminated else None,
            "insemination_time": _time(r["insemination_time"]) if inseminated else None,
            "sire_recorded": sire,
            "semen_type": semen,
            "technician_id": plan.ref("technicians", technician) if technician_is_text else None,
            "technician_recorded": technician if technician_is_text else None,
            "body_weight_kg": _decimal_or_none(r["body_weight_kg"]),
            "notes": _sentence(
                r["notes"],
                f"The technician column holds '{technician}'." if technician and not technician_is_text else None,
                "Inseminated is recorded, but with no date." if r["inseminated"] == "Yes" and when is None else None,
                f"Dataset record {rid}."),
            "source_reference": f"OVULITE_DATASETS/ai_records.csv; dataset record {rid}",
        }, "ai_records.csv")
        for s in steps[rid]:
            on = _date(s["treatment_date"])
            if on is None or not s["treatment"].strip():
                plan.note("insemination_treatments", s["ai_treatment_id"], "No date or treatment written; not imported.")
                continue
            plan.add("insemination_treatments", s["ai_treatment_id"], {
                "cycle_id": Ref("insemination_cycles", rid),
                "step": int(s["step"]),
                "treatment_date": on,
                "treatment_time": _time(s["treatment_time"]),
                "treatment_recorded": s["treatment"].strip()[:100],
            }, "ai_treatments.csv")
        status = r["pregnancy_status"]
        if status in ("Pregnant", "Not Pregnant"):
            plan.add("insemination_checks", rid, {
                "cycle_id": Ref("insemination_cycles", rid),
                "check_date": _date(r["pregnancy_check_date"]),
                "result": "Pregnant" if status == "Pregnant" else "Open",
                "result_recorded": _text(r["pregnancy_result_recorded"]),
                "notes": _sentence(
                    f"Days in calf recorded: {r['days_in_calf_recorded']}." if r["days_in_calf_recorded"] else None,
                    f"Days in pregnancy (months) recorded: {r['days_in_pregnancy_months']}."
                    if r["days_in_pregnancy_months"] else None,
                    f"Days in pregnancy recorded: {r['days_in_pregnancy']}." if r["days_in_pregnancy"] else None),
            }, "ai_records.csv")


def _plan_reported_figures(plan: ImportPlan, load) -> None:
    """SRS FR2.50 (migration 046): what a client report or a summary sheet wrote, kept as it wrote it and linked to
    its client and, where one matches, the transfer it describes. A view of the records, never a second record."""
    for line in load("client_pregnancy_reports.csv"):
        written = {k: v for k, v in line.items() if v and k not in ("report_line_id", "transfer_id")}
        result = line["pc1_result_recorded"] or line["pc1_status"]
        plan.add("reported_figures", line["report_line_id"], {
            "source": "client_report", "source_key": line["report_line_id"], "report": _text(line["report"]),
            "report_date": _date(line["report_date"]), "client_id": plan.ref("clients", _text(line["client_id"])),
            "transfer_id": plan.ref("et_transfers", _text(line["transfer_id"])),
            "label": f"Recipient {line['recipient_tag'] or 'not written'}" + (
                f", line {line['line_number']}" if line["line_number"] else ""),
            "value_as_written": _text(result), "fields": written,
            "matches_record": {"Yes": True, "Differs": False}.get(line["matches_transfer_record"]),
            "differences": _text(line["differences"]),
        }, "client_pregnancy_reports.csv")
    for row in load("reported_summaries.csv"):
        label = " / ".join(part for part in (row["section"], row["measure"], row["group"]) if part)
        plan.add("reported_figures", row["summary_id"], {
            "source": "summary_sheet", "source_key": row["summary_id"], "report": _text(row["report"]),
            "report_date": _date(row["report_date"]), "client_id": plan.ref("clients", _text(row["client_id"])),
            "transfer_id": None, "label": label or None,
            "value_as_written": _text(row["value_as_written"]) or _text(row["value"]),
            "fields": {k: v for k, v in row.items() if v and k != "summary_id"}, "matches_record": None,
            "differences": _text(row["note"]),
        }, "reported_summaries.csv")


def _plan_held_back_datasets(plan: ImportPlan, load, conflicts: list[dict]) -> None:
    for line in load("client_pregnancy_reports.csv"):
        if line["matches_transfer_record"] == "No transfer found":
            plan.flag("client_report_unmatched", line["report_line_id"],
                      f"{line['report']}: ET {line['et_date']}, recipient {line['recipient_tag']} matches no transfer.")
    for c in conflicts:
        if not re.search(r"\b(?:ET|REC|DON)-", c["record_id"]):
            plan.flag("lab_sheets_disagree", c["record_id"],
                      f"{c['topic']}: {c['first_recording']} / {c['second_recording']} ({c['note']}).")
    for name, reason in NOT_IMPORTED.items():
        rows = len(load(name))
        if rows:
            plan.hold(name.removesuffix(".csv"), "(whole file)", reason, rows)


# ── Validation ────────────────────────────────────────────────────────────────

_IN = re.compile(r"(\w+) IN \(([^)]*)\)")
_BETWEEN = re.compile(r"(\w+) BETWEEN (-?\d+) AND (-?\d+)")
_GE = re.compile(r"(\w+) >= (-?\d+)")


def _check_rules(table) -> tuple[dict[str, list], list[str]]:
    rules, unparsed = defaultdict(list), []
    for constraint in table.constraints:
        if not isinstance(constraint, CheckConstraint):
            continue
        text = str(constraint.sqltext)
        # A CASE rule is conditional ("a reason when the outcome is Not transferred"): its IN lists are conditions, not
        # a column's allowed values. Read as such, migration 035's rule refused every imported cycle's "Transferred".
        # The database enforces it; offline it is reported as not checked.
        if "CASE" in text.upper():
            unparsed.append(text)
            continue
        found = False
        for column, items in _IN.findall(text):
            rules[column].append(("in", {item.strip().strip("'") for item in items.split(",")}))
            found = True
        for column, low, high in _BETWEEN.findall(text):
            rules[column].append(("between", (int(low), int(high))))
            found = True
        for column, low in _GE.findall(text):
            rules[column].append(("ge", int(low)))
            found = True
        if not found:
            unparsed.append(text)
    return rules, unparsed


def _type_error(column, value) -> str | None:
    kind = column.type
    if isinstance(value, Ref):
        targets = {fk.column.table.name for fk in column.foreign_keys}
        return None if value.table in targets else f"refers to {value.table}, column points at {targets}"
    if isinstance(kind, Boolean):
        ok = isinstance(value, bool)
    elif isinstance(kind, Integer):
        ok = isinstance(value, int) and not isinstance(value, bool)
    elif isinstance(kind, Numeric):
        ok = isinstance(value, (int, Decimal)) and not isinstance(value, bool)
        if ok and kind.precision and kind.scale is not None and abs(value) >= 10 ** (kind.precision - kind.scale):
            return f"{value} does not fit NUMERIC({kind.precision},{kind.scale})"
    elif isinstance(kind, Date):
        ok = isinstance(value, date) and not isinstance(value, datetime)
    elif isinstance(kind, JSON):
        ok = isinstance(value, (dict, list))
    elif isinstance(kind, String):
        ok = isinstance(value, str)
        if ok and kind.length and len(value) > kind.length:
            return f"{len(value)} characters, column allows {kind.length}"
    else:
        ok = True
    return None if ok else f"{type(value).__name__} value for a {kind} column"


# The API's own rules for a new record of each table (FR2.45): the schemas the screens and the API validate with.
API_RULES = {"donors": DonorCreate, "recipients": RecipientCreate, "sires": SireCreate, "laboratories": LaboratoryBase,
             "opu_sessions": OPUSessionBase, "ivf_batches": IVFBatchBase, "embryos": EmbryoCreate,
             "et_transfers": ETTransferBase, "pregnancy_checks": PregnancyCheckCreate,
             "calving_records": CalvingRecordBase, "recipient_evaluations": RecipientEvaluationCreate}


def api_rule_problems(plan: ImportPlan) -> list[dict]:
    problems = []
    for table_name, schema in API_RULES.items():
        for row in plan.rows.get(table_name, []):
            fields = {k: (1 if isinstance(v, Ref) else v) for k, v in row.values.items()
                      if k in schema.model_fields and v is not None}
            try:
                schema.model_validate(fields)
            except ValidationError as exc:
                for item in exc.errors():
                    problems.append({"table": table_name, "record_id": row.key,
                                     "column": ".".join(str(p) for p in item["loc"]) or "record",
                                     "message": f"API rule: {item['msg'].removeprefix('Value error, ')}"})
    return problems


def api_rule_flags(plan: ImportPlan) -> list[dict]:
    """Each row breaking an API rule, as a question on its record (FR2.45, FR2.48), once per row."""
    by_row: dict[tuple, list[str]] = defaultdict(list)
    for problem in api_rule_problems(plan):
        by_row[(problem["table"], problem["record_id"])].append(problem["message"].removeprefix("API rule: "))
    return [{"kind": "breaks_entry_rule", "record_id": key, "table": table, "status": AWAITING,
             "detail": "Imported as recorded; a new record could not be saved so: " + "; ".join(messages)}
            for (table, key), messages in by_row.items()]


def validate_plan(plan: ImportPlan) -> dict:
    """Check every planned row against the schema. Errors would fail the insert; warnings would not."""
    errors, warnings, unparsed_all = [], [], {}
    for table_name, model, match in TABLES:
        table = model.__table__
        rules, unparsed = _check_rules(table)
        if unparsed:
            unparsed_all[table_name] = unparsed
        required = [c.name for c in table.columns if not c.nullable and c.name != "organization_id"
                    and (table_name, c.name) not in GIVEN_ON_FLUSH
                    and c.default is None and c.server_default is None
                    and not (c.primary_key and isinstance(c.type, Integer) and not c.foreign_keys)]
        uniques = [tuple(c.name for c in u.columns if c.name != "organization_id")
                   for u in table.constraints if isinstance(u, UniqueConstraint)]
        if match and match not in uniques:
            uniques.append(match)
        seen = defaultdict(dict)
        for row in plan.rows.get(table_name, []):
            def error(column, message):
                errors.append({"table": table_name, "record_id": row.key, "column": column, "message": message})

            for name, value in row.values.items():
                if name not in table.columns:
                    error(name, "no such column")
                    continue
                if value is None:
                    continue
                problem = _type_error(table.columns[name], value)
                if problem:
                    error(name, problem)
                if isinstance(value, Ref):
                    if not plan.get(value.table, value.key):
                        error(name, f"refers to {value.table} {value.key}, which is not planned")
                    continue
                for rule, arg in rules.get(name, []):
                    if (rule == "in" and value not in arg) or (rule == "between" and not arg[0] <= value <= arg[1]) \
                            or (rule == "ge" and value < arg):
                        error(name, f"{value!r} violates CHECK ({rule} {sorted(arg) if rule == 'in' else arg})")
            for name in required:
                if row.values.get(name) is None:
                    error(name, "required column is empty")
            for columns in uniques:
                if not all(c in row.values for c in columns):
                    continue
                key = tuple(row.values[c] for c in columns)
                if None in key and columns != match:
                    continue
                first = seen[columns].setdefault(key, row.key)
                if first != row.key:
                    error(",".join(columns), f"duplicates {first} on ({', '.join(columns)})")

    # A session is identified by its donors and date (TABLES): two planned sessions must not share them.
    pooled_donors = defaultdict(set)
    for link in plan.rows.get("opu_session_donors", []):
        pooled_donors[link.values["opu_id"].key].add(link.values["donor_id"])
    seen_sessions = {}
    for row in plan.rows.get("opu_sessions", []):
        key = (frozenset(pooled_donors.get(row.key) or {row.values.get("donor_id")}), row.values.get("opu_date"))
        first = seen_sessions.setdefault(key, row.key)
        if first != row.key:
            errors.append({"table": "opu_sessions", "record_id": row.key, "column": "donors,opu_date",
                           "message": f"duplicates {first} on its donors and date"})

    # SRS FR2.45 (Phase 4b): the rules a screen applies to a new record (pc1 on or after the ET date, BCS 1-5, CL
    # 0-50 mm, cleaved within the oocytes used ...), applied here to every table the screens write. A row that
    # breaks one is imported as recorded, never silently: it is listed here, becomes a review flag on its record
    # (`api_rule_flags`) and is marked "needs review" wherever it is listed (FR2.49).
    warnings.extend(api_rule_problems(plan))
    return {"errors": errors, "warnings": warnings, "unchecked_constraints": unparsed_all}


# ── Apply ─────────────────────────────────────────────────────────────────────

@dataclass
class ApplyResult:
    counts: dict[str, Counter] = field(default_factory=lambda: defaultdict(Counter))
    conflicts: list[dict] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)
    transfer_status: dict[str, str] = field(default_factory=dict)
    rounded: list[dict] = field(default_factory=list)


def _numeric_scales(session: Session) -> dict[str, dict[str, int]]:
    """Decimal places of each NUMERIC column in the connected database.

    A column can hold fewer decimal places than the source records, and PostgreSQL then rounds without any error:
    et_transfers.cl_measure_mm was NUMERIC(5,1) until migration 020, so a recorded 10.25 mm was stored as 10.3.
    Reading the scale from the database, not the models, keeps the report right on a database at any revision.
    """
    inspector = inspect(session.get_bind())
    scales = defaultdict(dict)
    for table_name, _, _ in TABLES:
        for column in inspector.get_columns(table_name):
            scale = getattr(column["type"], "scale", None)
            if isinstance(column["type"], Numeric) and scale is not None:
                scales[table_name][column["name"]] = scale
    return scales


def _same(a, b) -> bool:
    if a is None or b is None:
        return a is b
    numbers = (int, float, Decimal)
    if isinstance(a, numbers) and isinstance(b, numbers) and not isinstance(a, bool) and not isinstance(b, bool):
        return Decimal(str(a)) == Decimal(str(b))
    return a == b


def apply_plan(plan: ImportPlan, session: Session, organization_id: int, *, fill_missing: bool = False) -> ApplyResult:
    """Write the plan in the session's transaction. The caller commits or rolls back."""
    set_audit_actor(session, None, IMPORTER, "system", organization_id)
    # The importer sees voided records too (migration 026), so a record voided as entered in error is never imported
    # again as a new one. Only while it runs: the caller's own reads on the session leave them out again.
    before = session.info.get("include_voided")
    session.info["include_voided"] = True
    try:
        return _apply_plan(plan, session, organization_id, fill_missing)
    finally:
        if before is None:
            session.info.pop("include_voided", None)
        else:
            session.info["include_voided"] = before


def _apply_plan(plan: ImportPlan, session: Session, organization_id: int, fill_missing: bool) -> ApplyResult:
    result = ApplyResult()
    ids: dict[tuple[str, str], Any] = {}
    transfer_of_embryo = {row.values["embryo_id"].key: row for row in plan.rows.get("et_transfers", [])}
    new_batch = None
    scales = _numeric_scales(session)

    planned_donors = defaultdict(set)  # planned session -> dataset keys of its donors, for a pooled session
    for link in plan.rows.get("opu_session_donors", []):
        planned_donors[link.values["opu_id"].key].add(link.values["donor_id"].key if link.values["donor_id"] else None)

    for table_name, model, match in TABLES:
        pk = model.__table__.primary_key.columns.values()[0].name
        counts = result.counts[table_name]
        pending = []
        existing_rows = _Existing(session, model, table_name, match, organization_id)
        with session.no_autoflush:
            for row in plan.rows.get(table_name, []):
                values, unresolved = {}, []
                for name, value in row.values.items():
                    if isinstance(value, Ref):
                        value = ids.get((value.table, value.key))
                        if value is None:
                            unresolved.append(name)
                    values[name] = value
                # Store what the column will hold anyway, and say so, rather than let the database round silently.
                for name, scale in scales.get(table_name, {}).items():
                    value = values.get(name)
                    step = Decimal(1).scaleb(-scale)
                    if isinstance(value, Decimal) and value != value.quantize(step):
                        values[name] = value.quantize(step, rounding=ROUND_HALF_UP)
                        result.rounded.append({"table": table_name, "record_id": row.key, "column": name,
                                               "recorded": str(value), "stored": str(values[name]),
                                               "decimal_places": scale})
                hard = [n for n in unresolved if not model.__table__.columns[n].nullable]
                if unresolved and not hard:
                    result.skipped.append({"table": table_name, "record_id": row.key,
                                           "reason": f"reference left empty, its row was skipped ({', '.join(unresolved)})"})
                if hard:
                    counts["skipped"] += 1
                    result.skipped.append({"table": table_name, "record_id": row.key,
                                           "reason": f"depends on a skipped row ({', '.join(hard)})"})
                    continue

                donors = None
                if table_name == "opu_sessions":
                    donors = frozenset(ids.get(("donors", key)) for key in planned_donors[row.key])                         if row.key in planned_donors else frozenset({values["donor_id"]})
                existing = existing_rows.find(values, transfer_of_embryo.get(row.key), donors)
                if existing == "conflict":
                    counts["skipped"] += 1
                    result.skipped.append({"table": table_name, "record_id": row.key,
                                           "reason": "an existing transfer has this ET number with another ET date"})
                    continue
                if existing is None:
                    obj = model(organization_id=organization_id, **values)
                    session.add(obj)
                    pending.append((row, obj))
                    counts["inserted"] += 1
                    continue

                filled = False
                ignored = NOT_COMPARED.get(table_name, set())
                for name, value in values.items() if ignored is not None else ():
                    if name in ignored:
                        continue
                    current = getattr(existing, name)
                    if value is None or _same(current, value):
                        continue
                    if isinstance(current, dict) and isinstance(value, dict):
                        added = {k: v for k, v in value.items() if k not in current}
                        changed = sorted(k for k in value if k in current and current[k] != value[k])
                        if added and fill_missing:
                            setattr(existing, name, {**current, **added})
                            filled = True
                        if changed:
                            result.conflicts.append({"table": table_name, "record_id": row.key, "column": name,
                                                     "database": "keys differ", "dataset": ", ".join(changed)})
                        continue
                    if current is None:
                        if fill_missing or name in LINKS_ADDED_LATER.get(table_name, ()):
                            setattr(existing, name, value)
                            filled = True
                    elif name not in ANNOTATION_COLUMNS:
                        result.conflicts.append({"table": table_name, "record_id": row.key, "column": name,
                                                 "database": _jsonable(current), "dataset": _jsonable(value)})
                counts["filled" if filled else "existing"] += 1
                ids[(table_name, row.key)] = getattr(existing, pk)
                if table_name == "et_transfers":
                    result.transfer_status[row.key] = "duplicate"
        session.flush()
        for row, obj in pending:
            ids[(table_name, row.key)] = getattr(obj, pk)
            if table_name == "intake_batches":
                new_batch = obj
            elif table_name == "et_transfers":
                result.transfer_status[row.key] = "accepted"
            elif table_name == "case_metadata":
                session.add(CaseAudit(transfer_id=obj.transfer_id, organization_id=organization_id, actor=IMPORTER,
                                      action="import", details={"version": 1, "source_type": SOURCE_TYPE,
                                                                "source_reference": obj.source_reference,
                                                                "record": obj.data}))

    if new_batch is not None:
        new_batch.report = intake_report(plan, result)
    session.flush()
    # Each question on a transfer becomes a review flag in the queue, Open, once (migration 032, FR2.48), and since
    # Phase 4b each other question too, on the sire, donor, client, report line or sheet it concerns.
    from app.services.review_flags import sync_from_cases, sync_from_plan

    result.counts["review_flags"]["inserted"] += sync_from_cases(session, organization_id)
    result.counts["review_flags"]["inserted"] += sync_from_plan(session, organization_id,
                                                                plan.flags + api_rule_flags(plan), ids)
    return result


class _Existing:
    """One table's rows already in the organization, indexed by natural key: one query per table, not per row."""

    def __init__(self, session, model, table_name, match, organization_id):
        self.table_name, self.match = table_name, match
        pk = model.__table__.primary_key.columns.values()[0]
        rows = session.query(model).filter_by(organization_id=organization_id).order_by(pk).all()
        self.by_key, self.by_farm = {}, {}
        for row in rows:
            self.by_key.setdefault(tuple(getattr(row, c) for c in match), row)
            if table_name == "recipients" and row.laboratory_id is None:
                # Records loaded before laboratories existed have only a farm name.
                self.by_farm.setdefault((row.tag_id, row.farm_location), row)
        if table_name == "opu_sessions":
            # Found by its donors and date: a pooled session has no donor_id (migration 021).
            donors = defaultdict(set)
            for link in session.query(OPUSessionDonor).filter_by(organization_id=organization_id):
                donors[link.opu_id].add(link.donor_id)
            self.by_donors = {}
            for row in rows:
                found = donors[row.opu_id] or ({row.donor_id} if row.donor_id else set())
                self.by_donors.setdefault((frozenset(found), row.opu_date), row)
        if table_name == "embryos":
            self.transfers = {}
            for transfer in session.query(ETTransfer).filter_by(organization_id=organization_id).order_by(
                    ETTransfer.transfer_id):
                self.transfers.setdefault(transfer.et_number, transfer)
            self.by_id = {row.embryo_id: row for row in rows}

    def find(self, values, transfer_row, donors=None):
        if self.table_name == "opu_sessions":
            return self.by_donors.get((donors, values["opu_date"]))
        if self.table_name == "embryos":
            transfer = self.transfers.get(transfer_row.values["et_number"]) if transfer_row else None
            if transfer is None or transfer.embryo_id is None:
                return None
            if transfer.et_date != transfer_row.values["et_date"]:
                return "conflict"
            return self.by_id.get(transfer.embryo_id)
        found = self.by_key.get(tuple(values.get(c) for c in self.match))
        if found is not None and self.table_name == "et_transfers" and found.et_date != values["et_date"]:
            return "conflict"
        if found is None and self.table_name == "recipients":
            found = self.by_farm.get((values["tag_id"], values.get("farm_location")))
        return found


def _jsonable(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


# ── Reports ───────────────────────────────────────────────────────────────────

def intake_report(plan: ImportPlan, result: ApplyResult | None = None) -> dict:
    """The batch report, in the shape the intake history page reads."""
    flags = defaultdict(list)
    for row in plan.rows.get("case_metadata", []):
        flags[row.key] = [f["kind"] for f in row.values["data"]["review_flags"]]
    held = {h["record_id"]: h["reason"] for h in plan.held_back if h["dataset"] == "embryo_transfers"}
    if result:
        held.update({s["record_id"]: s["reason"] for s in result.skipped if s["table"] == "et_transfers"})
    rows = []
    for tid, sheet_row in sorted(plan.transfer_rows.items(), key=lambda item: item[1]):
        if tid in held:
            status, errors = "rejected", [held[tid]]
        else:
            status = result.transfer_status.get(tid, "rejected") if result else "accepted"
            errors = [f"review: {kind}" for kind in flags.get(tid, [])]
        rows.append({"row": sheet_row, "record_id": tid, "status": status, "errors": errors})
    statuses = Counter(r["status"] for r in rows)
    return {"total": len(rows), "accepted": statuses["accepted"], "rejected": statuses["rejected"],
            "duplicate": statuses["duplicate"], "incomplete": 0, "rows": rows, "importer": IMPORTER,
            "tables": {t: dict(c) for t, c in result.counts.items()} if result else
            {t: {"planned": len(r)} for t, r in plan.rows.items()}}


def build_report(plan: ImportPlan, validation: dict, mode: str, result: ApplyResult | None = None,
                 database: str | None = None, organization: str | None = None) -> dict:
    held = Counter()
    for h in plan.held_back:
        held[(h["dataset"], h["reason"] if h["record_id"] == "(whole file)" else _reason_group(h["reason"]))] += h["records"]
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mode": mode,
        "database": database,
        "organization": organization,
        "dataset_dir": plan.dataset_dir.name,
        "workbook_sha256": plan.workbook_sha256,
        "manifest": plan.manifest,
        "tables": {t: {"planned": len(plan.rows.get(t, [])), **(dict(result.counts[t]) if result else {})}
                   for t, _, _ in TABLES},
        "validation": {"errors": validation["errors"], "warnings": validation["warnings"],
                       "unchecked_constraints": validation["unchecked_constraints"]},
        "held_back_summary": [{"dataset": d, "reason": r, "records": n} for (d, r), n in held.items()],
        "held_back": plan.held_back,
        "review_flags_summary": dict(Counter(f["kind"] for f in plan.flags)),
        "review_flags": plan.flags,
        "notes": plan.notes,
        "conflicts_with_database": result.conflicts if result else [],
        "skipped_at_apply": result.skipped if result else [],
        "stored_rounded": result.rounded if result else [],
        "mapping": MAPPING,
        "not_imported": NOT_IMPORTED,
    }


def _reason_group(reason: str) -> str:
    """Collapse record-specific details so held-back reasons can be counted."""
    reason = re.sub(r"\((?:[^()]|\([^()]*\))*\)", "(…)", reason)
    reason = re.sub(r"\b(?:OPU|CYC|REC|DON|ET)-[\w-]+", "<record>", reason)
    return reason


FLAG_TEXT = {
    "possible_duplicate_sire": "Sire names that may be one bull. Kept as separate sires; noted on each.",
    "ambiguous_client": "Client names that may be another client or two clients. Kept as recorded on the transfer.",
    "pc1_pregnant_pc2_open": "Pregnant at PC1, not pregnant at PC2. Imported as recorded (PC2 Open); "
                             "no loss or abortion row is created.",
    "client_report_differs": "Client report line differs from the transfer register. The register is imported; "
                             "the difference is on the transfer's case metadata.",
    "client_report_unmatched": "Client report line that matches no transfer. Not imported.",
    "recorded_differently": "A value recorded differently in two places. The dataset's choice is imported; "
                            "both recordings are in the notes or case metadata.",
    "donor_code_not_one_to_one": "Register donor code that pairs with more than one lab tag. Not linked.",
    "treatment_cycle_unlinked": "Treatment cycle marked transferred that links to no transfer, or to two.",
    "order_line_unlinked": ("Order line that records a transfer or reports pregnancies but names no transfer (FR2.59). "
                            "Not linked; its figures stay reported, never counted."),
    "lab_sheets_disagree": "Two lab sheets give different counts for one session (pooled sessions, held back).",
}


def render_markdown(report: dict) -> str:
    out = []
    w = out.append
    title = {"offline": "dry run (offline, no database)", "database-dry-run": "dry run against a database",
             "commit": "committed"}[report["mode"]]
    w(f"# OVULITE_DATASETS import: {title}\n")
    w(f"Generated {report['generated_at']} by `backend/scripts/import_ovulite_datasets.py`.\n")
    if report["mode"] == "offline":
        w("No database was opened. Every planned row was checked against the SQLAlchemy model metadata: required "
          "columns, types, string lengths, numeric precision, CHECK lists, references between planned rows, and "
          "unique keys within the plan. Rows that already exist in a database can only be counted by a database dry "
          "run.\n")
    else:
        w(f"Database: `{report['database']}` · organization: `{report['organization']}`.")
        w("The dry run applied the plan inside a transaction and rolled it back; nothing was kept.\n"
          if report["mode"] == "database-dry-run" else "The transaction was committed.\n")
    errors, warnings = report["validation"]["errors"], report["validation"]["warnings"]
    w(f"**Validation:** {len(errors)} errors, {len(warnings)} warnings. "
      + ("The plan can be inserted as it stands." if not errors else "Fix the errors before importing.") + "\n")

    w("## Source\n")
    w(f"Workbook `docs/dataset/{WORKBOOK}` sha256 `{report['workbook_sha256'] or 'not available'}`.\n")
    w("| File | Rows | sha256 (first 16) |\n|---|---:|---|")
    for item in report["manifest"]:
        w(f"| {item['file']} | {item['rows']} | `{item['sha256'][:16]}` |")
    w("")

    w("## Rows by table\n")
    db = report["mode"] != "offline"
    w("| Table | Planned |" + (" Inserted | Already present | Filled | Skipped |" if db else "") + " Source |")
    w("|---|---:|" + ("---:|---:|---:|---:|" if db else "") + "---|")
    for table, counts in report["tables"].items():
        extra = "".join(f" {counts.get(k, 0)} |" for k in ("inserted", "existing", "filled", "skipped")) if db else ""
        w(f"| `{table}` | {counts['planned']} |{extra} {report['mapping'][table]} |")
    w("")

    w("## Validation\n")
    if errors:
        w("| Table | Record | Column | Problem |\n|---|---|---|---|")
        for e in errors[:200]:
            w(f"| {e['table']} | {e['record_id']} | {e['column']} | {e['message']} |")
        w("")
    else:
        w("No schema errors.\n")
    unchecked = report["validation"]["unchecked_constraints"]
    if unchecked:
        w("CHECK constraints not evaluated offline (the database still enforces them): "
          + "; ".join(f"`{t}`: {', '.join(v)}" for t, v in unchecked.items()) + ".\n")
    if warnings:
        w(f"**API-rule warnings ({len(warnings)}).** These rows insert, but the transfer API would refuse them "
          "if entered by hand. They are recorded values, kept as written.\n")
        grouped = defaultdict(list)
        for item in warnings:
            grouped[(item["column"], item["message"])].append(item["record_id"])
        w("| Field | Rule | Transfers |\n|---|---|---|")
        for (column, message), records in grouped.items():
            w(f"| {column} | {message} | {len(records)}: {', '.join(records[:12])}{' …' if len(records) > 12 else ''} |")
        w("")

    w("## Held back\n")
    w("Records with no honest place in the current schema. Nothing here is lost: it stays in the CSVs, and "
      "`import_*_report.json` lists every record.\n")
    w("| Dataset | Reason | Records |\n|---|---|---:|")
    for item in sorted(report["held_back_summary"], key=lambda i: (i["dataset"], -i["records"])):
        w(f"| {item['dataset']} | {item['reason']} | {item['records']} |")
    w("")

    w("## Open questions carried into the import\n")
    w(f"Each is a review flag with status \"{AWAITING}\". None was merged, reclassified or resolved by the "
      "importer. Every one is a record in `review_flags` (the review queue): a transfer's on the transfer (also in "
      "`case_metadata.data.review_flags`, migration 032), the others on the sire, donor, client, client-report line "
      "or lab sheet they concern (Phase 4b, FR2.48).\n")
    w("| Flag | Count | How it is kept |\n|---|---:|---|")
    for kind, count in report["review_flags_summary"].items():
        w(f"| `{kind}` | {count} | {FLAG_TEXT.get(kind, '')} |")
    w("")

    if db:
        w("## Differences from rows already in the database\n")
        conflicts = report["conflicts_with_database"]
        if conflicts:
            w("Existing values were kept. Columns that were empty in the database are filled only with "
              "`--fill-missing`.\n")
            w("| Table | Record | Column | Database | Dataset |\n|---|---|---|---|---|")
            for c in conflicts[:300]:
                w(f"| {c['table']} | {c['record_id']} | {c['column']} | {c['database']} | {c['dataset']} |")
            if len(conflicts) > 300:
                w(f"\n… {len(conflicts) - 300} more in the JSON report.")
        else:
            w("None.")
        w("")
        rounded = report["stored_rounded"]
        w("## Values the database stores rounded\n")
        if rounded:
            w(f"{len(rounded)} recorded values have more decimal places than their column holds. They are stored "
              "rounded; the value as written is kept in `case_metadata.data`. Widening a column is a schema change.\n")
            w("| Table | Record | Column | Recorded | Stored |\n|---|---|---|---|---|")
            for item in rounded:
                w(f"| {item['table']} | {item['record_id']} | {item['column']} | {item['recorded']} | {item['stored']} |")
        else:
            w("None.")
        w("")
        if report["skipped_at_apply"]:
            w("Skipped while applying:\n")
            for s in report["skipped_at_apply"][:100]:
                w(f"- {s['table']} {s['record_id']}: {s['reason']}")
            w("")

    w("## Values kept only in case metadata\n")
    counts = Counter((n["dataset"], _reason_group(n["message"])) for n in report["notes"])
    w("| Table it could not go to | Why | Records |\n|---|---|---:|")
    for (dataset, message), n in counts.most_common():
        w(f"| {dataset} | {message} | {n} |")
    w("")
    w("## Files not imported\n")
    for name, reason in report["not_imported"].items():
        w(f"- `{name}`: {reason}")
    return "\n".join(out) + "\n"
