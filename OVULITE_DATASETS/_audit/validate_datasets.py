"""Validate the OVULITE CSV datasets. Writes _audit/validation_results.txt.

    python OVULITE_DATASETS/_audit/validate_datasets.py

Every check prints PASS or FAIL with the numbers behind it. The KPI section
recomputes dashboard figures from the CSVs alone, as a dashboard would.
"""
import collections
import csv
import hashlib
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
SRC = OUT.parent / "docs" / "dataset" / "ET Summary.ods"
EXPECTED_SHA = "71266101434f33752958cb44ed6df727c2def6c8e7ebf4174282fff4af702c4e"
lines, failures = [], []


def say(s=""):
    lines.append(s)
    print(s)


def check(name, ok, detail):
    say(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    if not ok:
        failures.append(name)


def load(name):
    with open(OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


DATASETS = sorted(p.stem for p in OUT.glob("*.csv"))
D = {n: load(n) for n in DATASETS}
say(f"Datasets: {len(DATASETS)}")
for n in DATASETS:
    say(f"  {n:28} {len(D[n]):6} rows  {len(D[n][0]) if D[n] else 0:3} columns")
say()

# 0. Source untouched
check("Source workbook unchanged", hashlib.sha256(SRC.read_bytes()).hexdigest() == EXPECTED_SHA, f"sha256 {EXPECTED_SHA[:16]}…")

# 1-2. Coverage
cov = list(csv.DictReader(open(HERE / "sheet_coverage.csv", encoding="utf-8-sig")))
unm = list(csv.DictReader(open(HERE / "unmapped_rows.csv", encoding="utf-8-sig")))
check("All 38 worksheets reviewed", len(cov) == 38, f"{len(cov)} sheets in sheet_coverage.csv")
total_rows = sum(int(c["nonempty_rows"]) for c in cov)
used_rows = sum(int(c["rows_used"]) for c in cov)
check("Every non-empty workbook row accounted for", not unm and used_rows == total_rows,
      f"{used_rows} of {total_rows} non-empty rows used or recognised as layout; {len(unm)} unmapped")

# 3. Dates and shifted values
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
bad_dates, date_cells, out_of_window = [], 0, []
for n, rows in D.items():
    for col in (rows[0].keys() if rows else []):
        if col.endswith("_date") or col in ("et_date", "opu_date", "batch_date", "event_date", "freezing_date", "heat_date"):
            for r in rows:
                v = r[col]
                if not v:
                    continue
                date_cells += 1
                if not ISO.match(v):
                    bad_dates.append((n, col, v))
                elif not ("2023-01-01" <= v <= "2027-12-31"):
                    out_of_window.append((n, col, v))
check("Dates are ISO YYYY-MM-DD", not bad_dates, f"{date_cells} date cells; malformed: {bad_dates[:5]}")
check("Dates fall in a plausible window (2023-2027)", not out_of_window, f"outside: {out_of_window[:8]}")
farm_words = {"zayyan cattle farm", "model cattle farm", "dzf", "dzf dm"}
shifted = [r["transfer_id"] for r in D["embryo_transfers"] if (r["semen_type"] or "").casefold() in farm_words]
check("No farm names left in semen type", not shifted, f"{len(shifted)} rows")
nonnum_epd = [r["sire_id"] for r in D["sires"] if r["birth_weight_epd"] and not re.match(r"^-?\d+(\.\d+)?$", r["birth_weight_epd"])]
check("Sire BW EPD is numeric where present", not nonnum_epd, f"{nonnum_epd[:5]}")

# 4. Keys and duplicates
PK = {"farms": "farm_id", "clients": "client_id", "animals": "animal_id", "recipients": "recipient_id", "donors": "donor_id",
      "sires": "sire_id", "opu_sessions": "opu_session_id", "ivf_lab_batches": "ivf_batch_id", "embryos": "embryo_id",
      "recipient_treatment_cycles": "cycle_id", "recipient_treatments": "treatment_id", "embryo_transfers": "transfer_id",
      "pregnancy_followups": "followup_id", "ai_records": "ai_record_id", "ai_treatments": "ai_treatment_id",
      "client_orders": "order_id", "client_order_lines": "order_line_id", "client_pregnancy_reports": "report_line_id",
      "reported_summaries": "summary_id"}
for n, k in PK.items():
    ids = [r[k] for r in D[n]]
    dup = [i for i, c in collections.Counter(ids).items() if c > 1]
    check(f"{n}: {k} unique and filled", not dup and all(ids), f"{len(ids)} ids, {len(dup)} duplicated {dup[:3]}")
for n in ("embryo_transfers", "recipient_treatment_cycles", "ai_records", "client_pregnancy_reports"):
    k = PK[n]
    sig = collections.Counter(tuple(v for c, v in r.items() if c != k) for r in D[n])
    exact = sum(c - 1 for c in sig.values() if c > 1)
    say(f"       exact duplicates in {n} (all columns but the id): {exact}")
ets = D["embryo_transfers"]
same_rec_date = collections.Counter((r["recipient_id"], r["et_date"]) for r in ets)
check("Repeated recipient+date transfers are kept, not merged",
      all(c == 1 for c in same_rec_date.values()), f"{sum(1 for c in same_rec_date.values() if c > 1)} repeated (recipient is farm + tag)")

# 5. Relationships


def fk(child, col, parent, pcol, allow_blank=True):
    keys = {r[pcol] for r in D[parent]}
    vals = [r[col] for r in D[child] if r[col] or not allow_blank]
    missing = [v for v in vals if v not in keys]
    check(f"{child}.{col} -> {parent}.{pcol}", not missing, f"{len(vals)} links, {len(missing)} unresolved {missing[:3]}")


for child, col, parent, pcol in [
    ("embryo_transfers", "recipient_id", "recipients", "recipient_id"), ("embryo_transfers", "donor_id", "donors", "donor_id"),
    ("embryo_transfers", "sire_id", "sires", "sire_id"), ("embryo_transfers", "farm_id", "farms", "farm_id"),
    ("embryo_transfers", "client_id", "clients", "client_id"), ("embryo_transfers", "embryo_id", "embryos", "embryo_id"),
    ("embryo_transfers", "opu_session_id", "opu_sessions", "opu_session_id"), ("embryos", "transfer_id", "embryo_transfers", "transfer_id"),
    ("pregnancy_followups", "transfer_id", "embryo_transfers", "transfer_id"),
    ("recipient_treatment_cycles", "recipient_id", "recipients", "recipient_id"),
    ("recipient_treatment_cycles", "transfer_id", "embryo_transfers", "transfer_id"),
    ("recipient_treatments", "cycle_id", "recipient_treatment_cycles", "cycle_id"),
    ("opu_session_donors", "opu_session_id", "opu_sessions", "opu_session_id"), ("opu_session_donors", "donor_id", "donors", "donor_id"),
    ("ivf_lab_batches", "opu_session_id", "opu_sessions", "opu_session_id"), ("ivf_lab_batches", "sire_id", "sires", "sire_id"),
    ("opu_sessions", "farm_id", "farms", "farm_id"), ("recipients", "farm_id", "farms", "farm_id"),
    ("client_pregnancy_reports", "transfer_id", "embryo_transfers", "transfer_id"),
    ("client_pregnancy_reports", "client_id", "clients", "client_id"), ("client_order_lines", "order_id", "client_orders", "order_id"),
    ("client_order_lines", "transfer_id", "embryo_transfers", "transfer_id"), ("client_orders", "client_id", "clients", "client_id"),
    ("ai_treatments", "ai_record_id", "ai_records", "ai_record_id"), ("ai_records", "client_id", "clients", "client_id"),
    ("clients", "farm_id", "farms", "farm_id"),
]:
    fk(child, col, parent, pcol)
animal_ids = {r["animal_id"] for r in D["animals"]}
role_ids = {r["recipient_id"] for r in D["recipients"]} | {r["donor_id"] for r in D["donors"]} | {r["sire_id"] for r in D["sires"]}
check("animals.csv = recipients + donors + sires", animal_ids == role_ids, f"{len(animal_ids)} animals, {len(role_ids)} role records")
linked_cycles = sum(1 for r in D["recipient_treatment_cycles"] if r["transfer_id"])
yes_cycles = sum(1 for r in D["recipient_treatment_cycles"] if r["transferred"] == "Yes")
say(f"       treatment cycles marked ET=Yes: {yes_cycles}; linked to a transfer: {linked_cycles}")
rep = D["client_pregnancy_reports"]
say(f"       client report lines: {len(rep)}; matched to a transfer: {sum(1 for r in rep if r['transfer_id'])}; "
    f"agreeing: {sum(1 for r in rep if r['matches_transfer_record'] == 'Yes')}; differing: {sum(1 for r in rep if r['matches_transfer_record'] == 'Differs')}")

# 6. Pregnancy mapping
STATUSES = {"Pregnant", "Not Pregnant", "No result"}
for n, rec_col, st_col in [("embryo_transfers", "pc1_result_recorded", "pregnancy_status"),
                           ("pregnancy_followups", "result_recorded", "pregnancy_status"),
                           ("client_pregnancy_reports", "pc1_result_recorded", "pc1_status"),
                           ("ai_records", "pregnancy_result_recorded", "pregnancy_status")]:
    rows = D[n]
    wrong_open = [r[rec_col] for r in rows if (r[rec_col] or "").strip().casefold() in ("open", "non pregnant", "not pregnant") and r[st_col] != "Not Pregnant"]
    blank_neg = [r[st_col] for r in rows if not r[rec_col] and r[st_col] == "Not Pregnant"]
    odd = {r[st_col] for r in rows if r[st_col] and r[st_col] not in STATUSES}
    xt = collections.Counter((r[rec_col] or "(blank)", r[st_col] or "(none)") for r in rows)
    check(f"{n}: recorded negative -> Not Pregnant, blank never negative, statuses in vocabulary",
          not wrong_open and not blank_neg and not odd, f"mapping {dict(xt.most_common(8))}")
ai_seen = collections.Counter((r["animal_tag"], r["insemination_date"]) for r in D["ai_records"] if r["insemination_date"])
ai_repeats = [k for k, n in ai_seen.items() if n > 1]
check("ai_records: one record per animal and insemination date (a client's view is linked, not counted again)",
      not ai_repeats, f"{len(D['ai_records'])} records, repeated: {ai_repeats[:5]}")
ai_notes = [r["ai_record_id"] for r in D["ai_records"] if "seminated" in (r["pregnancy_result_recorded"] or "").casefold()]
check("ai_records: no procedure note in the result column", not ai_notes, f"{ai_notes[:6]}")
pc1_pos_lost = [r for r in ets if r["pregnancy_loss"] == "Yes"]
overwritten = [r["transfer_id"] for r in ets if (r["pc1_result_recorded"] or "").casefold() == "pregnant" and r["pregnancy_status"] != "Pregnant"]
check("A later loss never overwrites a positive PC1", not overwritten,
      f"{len(pc1_pos_lost)} transfers with a loss, PC1 status of those: {dict(collections.Counter(r['pregnancy_status'] for r in pc1_pos_lost))}; "
      f"positive PC1 shown as anything else: {len(overwritten)}")

# 7. Ranges and units
RANGES = [("embryo_transfers", "cl_size_mm", 5, 50), ("embryo_transfers", "weight_kg", 100, 900),
          ("embryo_transfers", "body_condition_score", 1, 5), ("embryo_transfers", "embryo_grade", 1, 4),
          ("embryo_transfers", "days_in_pregnancy", 0, 300), ("embryo_transfers", "heat_day", 0, 30),
          ("recipient_treatment_cycles", "cl_size_mm", 5, 50), ("recipient_treatment_cycles", "weight_kg", 100, 900),
          ("ivf_lab_batches", "oocytes_retrieved", 0, 200), ("ivf_lab_batches", "cleaved", 0, 200),
          ("ivf_lab_batches", "cleavage_rate", 0, 1), ("ivf_lab_batches", "a_grade_embryos", 0, 100),
          ("ai_records", "follicle_size_mm", 3, 30), ("ai_records", "body_weight_kg", 100, 900),
          ("pregnancy_followups", "days_after_transfer", 0, 320)]
for n, col, lo, hi in RANGES:
    vals = [r[col] for r in D[n] if r[col]]
    nonnum = [v for v in vals if not re.match(r"^-?\d+(\.\d+)?$", v)]
    out = [v for v in vals if v not in nonnum and not (lo <= float(v) <= hi)]
    check(f"{n}.{col} numeric within {lo}-{hi}", not nonnum and not out, f"{len(vals)} values; non-numeric {nonnum[:4]}; outside {out[:6]}")
lab = D["ivf_lab_batches"]
incons = [r["ivf_batch_id"] for r in lab if r["cleaved"] and r["oocytes_in_culture"] and float(r["cleaved"]) > float(r["oocytes_in_culture"])]
check("Cleaved never exceeds oocytes in culture", not incons, f"{incons[:5]}")

# 8. No JSON-style or raw-row columns
BANNED = {"source_cells_json", "source_row", "source_sheet", "link_status", "raw_data", "row_array"}
bad_cols = [(n, c) for n in DATASETS for c in (D[n][0].keys() if D[n] else []) if c in BANNED or "json" in c.lower()]
json_cells = [(n, c, v[:30]) for n in DATASETS for r in D[n] for c, v in r.items() if v and v.lstrip()[:1] in "{[" and v.rstrip()[-1:] in "}]"]
check("No JSON or raw-row columns", not bad_cols, f"{bad_cols}")
check("No JSON-like cell values", not json_cells, f"{json_cells[:3]}")

# 9. Excel compatibility
excel_issues = []
for n in DATASETS:
    raw = (OUT / f"{n}.csv").read_bytes()
    if not raw.startswith(b"\xef\xbb\xbf"):
        excel_issues.append((n, "no UTF-8 BOM"))
    rows = list(csv.reader(raw.decode("utf-8-sig").splitlines()))
    widths = {len(r) for r in rows if r}
    if len(widths) != 1:
        excel_issues.append((n, f"ragged rows {widths}"))
    for r in D[n]:
        for c, v in r.items():
            if len(v) > 32000:
                excel_issues.append((n, f"{c} cell too long"))
            if v[:1] in ("=", "+", "@") and not re.match(r"^\+?\d", v):
                excel_issues.append((n, f"{c} starts with a formula character: {v[:20]}"))
check("CSVs open cleanly in Excel (BOM, rectangular, no formula cells)", not excel_issues, f"{excel_issues[:5]}")
datey_tags = sorted({r["tag"] for r in D["animals"] if re.match(r"^\d{1,2}[/-]\d{1,2}$|^\d{1,2}-[A-Za-z]{3}$", r["tag"])})
say(f"       note: {len(datey_tags)} tags look like dates to Excel (e.g. {datey_tags[:6]}); open those files via Data > From Text/CSV with the tag column as Text")

# 10. Dashboard KPIs recomputed from the CSVs
say()
say("Dashboard KPIs computed from the CSVs alone")
st = collections.Counter(r["pregnancy_status"] for r in ets)
resolved = st["Pregnant"] + st["Not Pregnant"]
say(f"  registered animals {len(D['animals'])} (recipients {len(D['recipients'])}, donors {len(D['donors'])}, sires {len(D['sires'])})")
say(f"  embryo transfers {len(ets)}; PC1 pregnant {st['Pregnant']}, not pregnant {st['Not Pregnant']}, no result {st['No result']}")
say(f"  PC1 pregnancy rate {st['Pregnant']}/{resolved} = {st['Pregnant'] / resolved:.1%}")
ff = collections.defaultdict(collections.Counter)
for r in ets:
    ff[r["embryo_type"]][r["pregnancy_status"]] += 1
for k, c in ff.items():
    say(f"  {k}: {c['Pregnant']}/{c['Pregnant'] + c['Not Pregnant']} = {c['Pregnant'] / max(1, c['Pregnant'] + c['Not Pregnant']):.1%} (no result {c['No result']})")
say(f"  pregnancy losses recorded {sum(1 for r in ets if r['pregnancy_loss'] == 'Yes')}; calvings recorded {sum(1 for r in ets if r['calving_outcome'])}")
say(f"  OPU sessions {len(D['opu_sessions'])} (lab reports {sum(1 for r in D['opu_sessions'] if r['record_basis'].startswith('Laboratory'))}, "
    f"from transfer records {sum(1 for r in D['opu_sessions'] if r['record_basis'].startswith('Transfer'))}); IVF batches {len(lab)}")
say(f"  AI records {len(D['ai_records'])} (kept out of ET rates); AI pregnant {sum(1 for r in D['ai_records'] if r['pregnancy_status'] == 'Pregnant')}")
month = collections.Counter(r["et_date"][:7] for r in ets if r["et_date"])
say(f"  transfers per month: {dict(sorted(month.items()))}")
summ = {r["measure"]: r["value"] for r in D["reported_summaries"] if r["report"].startswith("Breakdown of IVF")}
say(f"  workbook's own 'Breakdown of IVF Pregnancies': First PD {summ.get('First PD')}, 2nd PD {summ.get('2nd PD')}, "
    f"Abortions {summ.get('Abortions')} (reported totals; not recomputed or reconciled)")

say()
say(f"RESULT: {'ALL CHECKS PASSED' if not failures else f'{len(failures)} FAILED: ' + '; '.join(failures)}")
(HERE / "validation_results.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
