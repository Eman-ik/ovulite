"""Write the lists that people answer: the vet team's questions and the inseminations with no result.

    python OVULITE_DATASETS/_audit/write_review_lists.py

Reads ai_records.csv and _audit/import_dry_run_report.json, so run build_datasets.py and the importer's dry run first.
Writes docs/review/. The CSVs hold people's answers, so an existing one is never overwritten without --force.
Nothing here changes a record: answers are applied later by an administrator (FR2.48).
"""
import csv
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASETS = HERE.parent
OUT = DATASETS.parent / "docs" / "review"
QUESTIONS_CSV = OUT / "vet_questions.csv"
RESULTS_CSV = OUT / "insemination_results_needed.csv"

# kind: (group, plain name, who can answer, what we ask). Order is the order of the session.
KINDS = {
    "pc1_pregnant_pc2_open": ("Pregnancy results", "Pregnant at the first check, not pregnant at the second", "Vet team",
                              "Was this a pregnancy loss or a recording error? If a loss, give the date if known."),
    "client_report_differs": ("Pregnancy results", "A client's report differs from the transfer register", "Vet team",
                              "Which is right, the client's report or the register?"),
    "client_report_unmatched": ("Pregnancy results", "A client's report line matches no transfer", "Vet team",
                                "Which transfer does this line belong to, if any?"),
    "insemination_not_confirmed": ("Inseminations", "An insemination with no sire, technician or result written", "Vet team",
                                   "Was this cow inseminated? If yes: who did it, with which sire, and what was the result?"),
    "insemination_result_only": ("Inseminations", "A result written, but no insemination", "Vet team",
                                 "Was this cow inseminated? If yes, on what date and with which sire?"),
    "recorded_differently": ("Values recorded twice", "A value recorded differently in two places", "Vet team",
                             "Which recording is right?"),
    "lab_sheets_disagree": ("Values recorded twice", "Two lab sheets give different counts for one session", "Lab",
                            "Which sheet is right?"),
    "possible_duplicate_sire": ("Names and links", "Two sire names that may be one bull", "Vet team",
                                "Are these the same bull?"),
    "ambiguous_client": ("Names and links", "A client name that may be another client", "Vet team with the administrator",
                         "Is this the same client as the other name, or a different one?"),
    "donor_code_not_one_to_one": ("Names and links", "A donor code that pairs with more than one lab tag", "Lab",
                                  "Which lab tag belongs to this donor?"),
    "treatment_cycle_unlinked": ("Names and links", "A treatment cycle marked transferred, with no matching transfer or with two", "Vet team",
                                 "Which transfer does this cycle belong to, or was no transfer done?"),
}

OTHER_QUESTIONS = [
    ("Pooled egg collections", "When several donors share one collection session, how should it count in each donor's statistics? Until answered, these sessions are left out of per-donor yields and shown separately."),
    ("\"Abort 152 days\"", "In a loss written this way, is the number days of gestation or days since the transfer? It is kept as written."),
    ("Periods", "How long should a client's embryos be stored by default (proposed: 2 years), and how long is the insemination block period (proposed: 60 days)?"),
    ("P4 and CL blood flow", "Should these be collected routinely? They are optional fields today, and rarely filled in."),
    ("Embryo grades", "Do grades 1 and 2 both count as usable? This decides what an embryo-grading model could be asked to answer."),
    ("Recipients pregnant with no recorded outcome", "A recipient recorded Pregnant is held from a new transfer or protocol for 300 days after her transfer, unless a calving or loss is recorded; after that the system accepts her with a reminder to record the outcome (owner's decision DEC-87, 12 November 2026; SRS OI-21). Is 300 days right for this programme?"),
]


def safe(value):
    """A cell a spreadsheet would run as a formula is kept as text."""
    text = "" if value is None else str(value)
    return f"'{text}" if text[:1] in ("=", "+", "-", "@") else text


def write_csv(path, header, rows, force):
    if path.exists() and not force:
        print(f"{path.name}: already exists, kept (it may hold answers). Use --force to replace it.")
        return
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows([safe(cell) for cell in row] for row in rows)
    print(f"{path.name}: {len(rows)} rows")


def main():
    force = "--force" in sys.argv[1:]
    OUT.mkdir(parents=True, exist_ok=True)
    report = json.loads((HERE / "import_dry_run_report.json").read_text(encoding="utf-8"))
    with open(DATASETS / "ai_records.csv", encoding="utf-8-sig", newline="") as handle:
        inseminations = list(csv.DictReader(handle))

    with open(DATASETS / "ai_treatments.csv", encoding="utf-8-sig", newline="") as handle:
        separate_ai_step = {r["ai_record_id"] for r in csv.DictReader(handle) if (r["treatment"] or "").strip().casefold() == "ai"}

    questions = [{"kind": f["kind"], "record": f["record_id"], "found": f["detail"]} for f in report["review_flags"]]
    missing = [r for r in inseminations if r["inseminated"] == "Yes" and r["pregnancy_status"] == "No result"]

    def shows(r):
        if r["technician"] or r["sire_recorded"]:
            return "An AI step with a time, and a technician"
        if r["ai_record_id"] in separate_ai_step:
            return "An AI step with a time; no technician or sire"
        return "Only a GnRH+AI step; no technician or sire"

    for r in missing:
        if not (r["technician"] or r["sire_recorded"]):
            questions.append({"kind": "insemination_not_confirmed", "record": f"{r['ai_record_id']}, cow {r['animal_tag']}",
                              "found": f"{r['insemination_date']}: {shows(r)}. No result."})
    for r in inseminations:
        if r["inseminated"] != "Yes" and r["pregnancy_status"] != "No result":
            questions.append({"kind": "insemination_result_only", "record": f"{r['ai_record_id']}, cow {r['animal_tag']}",
                              "found": f"Result written: {r['pregnancy_result_recorded']}. No insemination written."})

    unknown = {q["kind"] for q in questions} - set(KINDS)
    if unknown:
        raise SystemExit(f"No wording for: {sorted(unknown)}")
    order = list(KINDS)
    questions.sort(key=lambda q: order.index(q["kind"]))

    write_csv(QUESTIONS_CSV,
              ["question", "group", "topic", "who_can_answer", "record", "what_we_found", "what_we_ask", "answer", "answered_by", "answer_date"],
              [[n, KINDS[q["kind"]][0], KINDS[q["kind"]][1], KINDS[q["kind"]][2], q["record"], q["found"], KINDS[q["kind"]][3], "", "", ""]
               for n, q in enumerate(questions, 1)], force)
    write_csv(RESULTS_CSV,
              ["ai_record", "cow", "insemination_date", "insemination_time", "sire_recorded", "technician", "what_the_workbook_shows",
               "was_inseminated", "result", "check_date", "source_of_the_answer", "answered_by"],
              [[r["ai_record_id"], r["animal_tag"], r["insemination_date"], r["insemination_time"], r["sire_recorded"], r["technician"], shows(r), "", "", "", "", ""]
               for r in missing], force)

    counts = Counter(q["kind"] for q in questions)
    first = {}
    for q in questions:
        first.setdefault(q["kind"], q)
    lines = ["# Questions for the vet team", "",
             f"Prepared {date.today().day} {date.today():%B %Y} from the programme's master workbook. **{len(questions)} questions** on records, and {len(OTHER_QUESTIONS)} general ones.", "",
             "These are places where the records disagree or cannot be read with confidence. Software cannot settle them, and nothing has been changed:",
             "both recordings are kept, and no record has been merged or reclassified. Until a question is answered, the figures keep the value as recorded.", "",
             "**How to answer.** Open [vet_questions.csv](vet_questions.csv) in a spreadsheet. It has one row per question. Fill in the last three columns:",
             "`answer`, `answered_by` and `answer_date`. If you are not sure, say so: \"cannot tell\" is a useful answer.", ""]
    groups = list(dict.fromkeys(v[0] for v in KINDS.values()))
    for group in groups:
        lines += [f"## {group}", "", "| Topic | Questions | Who can answer | What we ask | Example |", "|---|---:|---|---|---|"]
        for kind, (g, name, who, ask) in KINDS.items():
            if g == group and counts[kind]:
                example = f"{first[kind]['record']}: {first[kind]['found']}".replace("|", "/")
                lines.append(f"| {name} | {counts[kind]} | {who} | {ask} | {example} |")
        lines.append("")
    lines += ["## General questions", "", "| Topic | What we ask |", "|---|---|"]
    lines += [f"| {topic} | {ask} |" for topic, ask in OTHER_QUESTIONS]
    (OUT / "VET_QUESTIONS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"VET_QUESTIONS.md: {len(questions)} questions: {dict(counts)}")


if __name__ == "__main__":
    main()
