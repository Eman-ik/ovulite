"""Generate DATA_DICTIONARY.md and WORKBOOK_COVERAGE.md from the CSVs.

    python OVULITE_DATASETS/_audit/write_docs.py

Fails if any CSV column lacks a description, so the dictionary cannot drift
from the files. Fill rates and examples are read from the data.
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent

REC = "as written in the workbook"
DATASETS = {
    "farms": ("Farms and sites where animals are kept or procedures happen.", "one farm", {
        "farm_id": "Short readable ID used by every other file.",
        "farm_name": "Name used in OVULITE.",
        "farm_type": "DayZee (own) or Client farm.",
        "location": "City, where the workbook gives one.",
        "also_recorded_as": "Other spellings of this farm found in the workbook, merged into this record.",
        "recipients_recorded": "Recipients belonging to this farm in recipients.csv.",
        "transfers_recorded": "Embryo transfers performed at this farm.",
        "lab_opu_sessions_recorded": "OPU sessions in a laboratory report for this farm.",
        "notes": "Why the farm was kept separate or merged."}),
    "clients": ("Clients (customers) named in the workbook.", "one client", {
        "client_id": "Readable ID used by transfers, orders and reports.",
        "client_name": "Name used in OVULITE.",
        "farm_id": "The client's farm, where the client and farm are the same business.",
        "also_recorded_as": "Other spellings merged into this client.",
        "transfers_recorded": "Transfers whose Client column names this client.",
        "notes": "Why a name was or was not merged (shared and unclear names are kept as recorded)."}),
    "animals": ("Every animal in one list: recipients, donors and sires.", "one animal in one role", {
        "animal_id": "Same ID as in recipients.csv, donors.csv or sires.csv.",
        "tag": f"Ear tag or name, {REC}. Leading zeros, slashes and hyphens are kept.",
        "role": "Recipient, Donor or Sire.",
        "sex": "Female for donors and recipients, Male for sires (follows from the role).",
        "farm_id": "Farm, where recorded. Donors in the transfer register and sires have none.",
        "breed": "Breed, with spelling standardised (see DATA_VALIDATION_REPORT.md).",
        "cow_or_heifer": "Recipients only: Cow or Heifer.",
        "first_record_date": "Earliest date the animal appears in any record.",
        "last_record_date": "Latest date the animal appears in any record."}),
    "recipients": ("Recipient cows and heifers that received (or were prepared for) an embryo.", "one recipient (farm + tag)", {
        "recipient_id": "REC-<farm>-<tag>. The same tag on two farms is two animals.",
        "tag": f"Ear tag, {REC}.",
        "farm_id": "Farm the recipient belongs to.",
        "breed": "Most frequently recorded breed (differences are listed in _audit/recording_conflicts.csv).",
        "cow_or_heifer": "Cow or Heifer, most frequently recorded.",
        "transfers_recorded": "Embryo transfers to this recipient. Every attempt counts.",
        "treatment_cycles_recorded": "Synchronisation cycles in the treatment log.",
        "first_record_date": "Earliest treatment or transfer date.",
        "last_record_date": "Latest treatment or transfer date.",
        "notes": "For example: recorded only in the treatment log."}),
    "donors": ("Donor cows whose oocytes were collected.", "one donor", {
        "donor_id": "DON-<tag> for donors in the transfer register; DON-<farm>-<tag> for donors in a client farm's lab report.",
        "tag": f"Tag, {REC} (read as displayed: the workbook stored some tags such as 2/4 as dates).",
        "farm_id": "Client farm, for lab-report donors only.",
        "breed": "Most frequently recorded breed.",
        "birth_weight_epd": "Birth-weight expected progeny difference, as recorded on transfers.",
        "record_basis": "Transfer register, or Laboratory OPU report (farm-scoped tag).",
        "also_recorded_as": "Another identifier a client report uses for the same donor, kept only when the pairing is one-to-one.",
        "opu_sessions_recorded": "OPU sessions this donor took part in (pooled sessions count for each donor).",
        "transfers_recorded": "Transfers of this donor's embryos.",
        "first_record_date": "Earliest OPU or transfer date.",
        "last_record_date": "Latest OPU or transfer date."}),
    "sires": ("Bulls whose semen was used.", "one sire name as recorded", {
        "sire_id": "SIR-<name>. Each distinct spelling is its own record until someone confirms otherwise.",
        "name": f"Bull name, {REC}.",
        "breed": "Most frequently recorded breed.",
        "birth_weight_epd": "Birth-weight EPD, as recorded on transfers.",
        "semen_types_used": "Semen types recorded with this bull (Conventional, Sexed, Sexed (female)).",
        "possibly_same_as": "Other sire records whose name looks like the same bull. Unconfirmed: check before merging.",
        "transfers_recorded": "Transfers using this bull's embryos.",
        "ivf_batches_recorded": "Lab IVF batches using this bull.",
        "first_record_date": "Earliest date recorded.",
        "last_record_date": "Latest date recorded."}),
    "opu_sessions": ("Ovum pick-up sessions.", "one OPU session (one row of a lab report, or one donor and date in the transfer register)", {
        "opu_session_id": "OPU-<farm>-<date>-<n> for lab reports; OPU-<date>-<donor> for sessions known from transfers.",
        "opu_date": "Date of the OPU.",
        "farm_id": "Client farm, for lab-report sessions. Not recorded for sessions known only from transfers (lab: DZF).",
        "donor_tags_as_recorded": f"Donor tag(s) {REC}. 'a+b' means oocytes from two cows were pooled.",
        "donor_count": "Number of donors in the session (2 for pooled sessions).",
        "record_basis": "Laboratory OPU report, or Transfer records (the transfer sheet gives the OPU date and donor).",
        "technician": "OPU technician.",
        "lab_session_number": "The laboratory's own session number (Sheet34).",
        "oocytes_retrieved": "Oocytes retrieved / sent to the lab. Blank when not recorded.",
        "transfers": "Transfers using embryos from this session (transfer-register sessions only)."}),
    "opu_session_donors": ("Which donors took part in which OPU session (needed because sessions can pool two donors).", "one donor in one session", {
        "opu_session_id": "Session.", "donor_id": "Donor.", "donor_tag": f"Donor tag {REC}."}),
    "ivf_lab_batches": ("IVF laboratory results for each OPU session.", "one fertilisation batch (one lab-report row)", {
        "ivf_batch_id": "IVF-<same suffix as the OPU session>.",
        "opu_session_id": "Session the oocytes came from.",
        "batch_date": "OPU / IVF date.",
        "farm_id": "Client farm.",
        "donor_tags_as_recorded": f"Donor tag(s) {REC}.",
        "sire_id": "Bull used, where recorded.",
        "sire_name": f"Bull name {REC}.",
        "semen_type": "Semen type (the Ghani and Matrix sheets head this column 'Embryo Type'; values are semen types).",
        "embryologist_code": "Embryologist initials (MS, MU, JZ) from Sheet34.",
        "oocytes_retrieved": "Oocytes retrieved / to lab.",
        "oocytes_in_maturation": "Oocytes put into maturation (Sheet34; inferred column, the sheet has no header).",
        "oocytes_in_culture": "Oocytes in culture: the cleavage denominator (Sheet34; inferred column).",
        "cleaved": "Cleaved oocytes.",
        "cleavage_rate": "Cleaved ÷ oocytes in culture (or to lab), as a 0–1 fraction. Blank when the sheet shows an error or a value above 1.",
        "embryos_day6": "Embryos at day 6.", "embryos_day7": "Embryos at day 7.", "embryos_day8": "Embryos at day 8.",
        "embryos_unlabelled_column": "Sheet34 has a fourth embryo count, included in its total, with no heading. Kept, meaning unknown.",
        "embryos_discarded": "Embryos discarded.",
        "embryos_discarded_second_column": "Easter Dairy 2 OPU has two columns both headed 'Discarded Embryo'; this is the second.",
        "embryos_preserved": "Embryos preserved.",
        "total_embryos": "Total embryos as written.",
        "a_grade_embryos": "Grade A embryos available for transfer.",
        "unlabelled_value_column_h": "A small number in Sheet34 column H with no heading. Kept, meaning unknown."}),
    "embryos": ("Embryos that were transferred.", "one embryo, identified by the transfer that used it", {
        "embryo_id": "EMB-<transfer_id>. The workbook has no laboratory embryo IDs.",
        "identity_basis": "States that the embryo is known only from the transfer sheet.",
        "transfer_id": "Transfer that used this embryo.",
        "donor_id": "Donor (blank for pooled-donor embryos).", "donor_tag": f"Donor tag {REC}.",
        "sire_id": "Sire.", "sire_name": f"Sire name {REC}.",
        "opu_session_id": "OPU session the embryo came from.", "opu_date": "OPU date.",
        "embryo_stage": "IETS stage (4–8) as written; '6,7' means two stages were written.",
        "embryo_grade": "IETS quality grade (1 = excellent).",
        "embryo_type": "Fresh or Frozen.",
        "cane_number": "Storage cane, for frozen embryos.",
        "freezing_date": "Date frozen.",
        "culture_media": "Culture medium (Vettyle, Vitrogen).",
        "semen_type": "Semen type used to produce the embryo.",
        "status": "Transferred (every embryo here was transferred)."}),
    "recipient_treatment_cycles": ("Recipient synchronisation cycles from the treatment log (Recipients Data).", "one treatment cycle for one recipient", {
        "cycle_id": "CYC-<the log's Index number>.",
        "recipient_id": "Recipient.", "recipient_tag": f"Tag {REC}.", "farm_id": "Farm (DZF or DZF-DM).",
        "synchronisation_group": "Group number in the log's Protocol column (cows synchronised together).",
        "start_date": "First treatment date.",
        "ovarian_status_at_start": f"Ovarian findings at the start, {REC} (e.g. RCL,LSF = right CL, left small follicle).",
        "heat_observed": "Yes / No.", "heat_date": "Date of heat, where the Heat column holds a date.",
        "cl_check_date": "Date of the CL check before transfer.",
        "cl_present": "Yes / No.", "cl_side": "Left / Right.", "cl_size_mm": "CL size in millimetres.",
        "transferred": "Yes if the cycle ended in an embryo transfer, No if not. A 'No' row is not a transfer.",
        "et_date": "Transfer date, where transferred.",
        "transfer_id": "The matching transfer in embryo_transfers.csv (same recipient and date).",
        "transfer_link_note": "Why a transferred cycle has no matching transfer.",
        "weight_kg": "Body weight in kg.",
        "donor_recorded": f"Donor {REC} in the log.", "donor_breed_recorded": f"Donor breed {REC} (codes such as GBR).",
        "sire_recorded": f"Sire {REC} in the log.", "sire_breed_recorded": f"Sire breed {REC}.",
        "embryos_or_straws": "Embryos or straws used.",
        "embryo_number_recorded": "The log's EmbID: a position number (1–17, repeating), not a unique embryo ID.",
        "embryo_day": "Embryo day (6, 7, D7…).", "embryo_stage": "Embryo stage.",
        "embryo_quality": "Embryo quality (1, A, B…).", "embryo_type_recorded": f"Fresh / Frozen / DT / Vit, {REC}.",
        "et_technician": "ET technician.",
        "pregnancy_check_result_recorded": f"Pregnancy check result {REC}.",
        "pregnancy_status": "Pregnant / Not Pregnant / No result (see DASHBOARD_METRICS.md). 'Aborted' is shown as Pregnant with an abort date.",
        "pregnancy_check_date": "Date of the pregnancy check.",
        "expected_calving_date": "Expected calving date.",
        "heat_after_et": "Heat seen after transfer.",
        "abort_date": "Date of abortion, where recorded."}),
    "recipient_treatments": ("Each treatment step within a synchronisation cycle.", "one treatment on one date", {
        "treatment_id": "<cycle_id>-T<step>.", "cycle_id": "Cycle.", "recipient_id": "Recipient.", "recipient_tag": f"Tag {REC}.",
        "step": "Order within the cycle (1–4).", "treatment_date": "Date given.",
        "treatment": f"Drugs given, {REC} (e.g. CIDR+E2, CIDR OUT+PG+ECG, GnRH)."}),
    "embryo_transfers": ("Every embryo transfer in the ET register (ET Data sheet).", "one embryo transfer", {
        "transfer_id": "ET-<# ET number>.", "et_number": "The register's # ET.",
        "et_date": "Transfer date.", "synchronisation_date": "Synchronisation start date.",
        "laboratory": "Laboratory (DZF).", "satellite": "Satellite (DZF).", "customer": f"Customer ID column, {REC}.",
        "client_id": "Client, where the Client column names one.", "client_as_recorded": f"Client column {REC}.",
        "farm_id": "Farm where the transfer happened (ET Location).",
        "recipient_id": "Recipient (farm + tag).", "recipient_tag": f"Recipient tag {REC}.",
        "recipient_breed": "Recipient breed (the workbook's second 'Recipient ID' column).",
        "cow_or_heifer": "Cow or Heifer.", "weight_kg": "Recipient weight in kg.",
        "body_condition_score": "Body condition score (1–5).",
        "heat_observed": "Yes when heat was recorded.", "heat_day": "Day of the cycle at heat.",
        "cl_side": "Corpus luteum side.", "cl_size_mm": "Corpus luteum size in mm.",
        "protocol": "Synchronisation protocol.",
        "embryo_id": "Embryo (embryos.csv).", "embryo_stage": "IETS stage as written.", "embryo_grade": "IETS grade.",
        "embryo_type": "Fresh or Frozen.", "cane_number": "Cane, for frozen embryos.", "freezing_date": "Date frozen.",
        "culture_media": "Culture medium.",
        "opu_session_id": "OPU session the embryo came from.", "opu_date": "OPU date.",
        "donor_id": "Donor (blank for pooled donors).", "donor_tag": f"Donor tag {REC}.", "donor_breed": "Donor breed.",
        "sire_id": "Sire.", "sire_name": f"Sire {REC}.", "sire_breed": "Sire breed.",
        "semen_type": "Conventional, Sexed or Sexed (female).",
        "et_technician": "Technician who transferred.", "et_assistant": "Assistant.",
        "pc1_date": "First pregnancy check date.",
        "pc1_result_recorded": f"First check result {REC} (Pregnant / Open / Recheck / blank).",
        "pregnancy_status": "Status at the first check: Pregnant, Not Pregnant (recorded 'Open'), or No result (no confirmed result). Never changed by a later loss.",
        "pc2_date": "Second check date.",
        "pc2_result_recorded": f"Second check {REC}; may hold Calved, Stillbirth or an abortion.",
        "pc2_status": "Status at the second check, when it was a check.",
        "pregnancy_loss": "Yes if an abortion or fetal death is recorded.",
        "pregnancy_loss_recorded": f"The loss {REC} (e.g. 'Abort 152 days').",
        "calving_outcome": "Calved or Stillbirth, where recorded.",
        "latest_status": "Most recent known state: Pregnant, Not Pregnant, No result, Pregnancy lost, Calved or Stillbirth.",
        "followup_conflict": "Set when the checks disagree (e.g. pregnant at PC1, not pregnant at PC2). Says whether an abortion is written elsewhere on the row.",
        "days_in_pregnancy": "Days in pregnancy (DIP) as written.",
        "expected_calving_date": "Expected calving date."}),
    "pregnancy_followups": ("Each pregnancy check, loss and calving after a transfer.", "one follow-up event", {
        "followup_id": "<transfer_id>-F<n>.", "transfer_id": "Transfer.", "recipient_id": "Recipient.",
        "sequence": "Order after the transfer.", "event": "Pregnancy check, Pregnancy loss or Calving.",
        "check_label": "1st pregnancy check, 2nd pregnancy check, or the column the event came from.",
        "event_date": "Date, where recorded.", "days_after_transfer": "Days from transfer to this event.",
        "result_recorded": f"Result {REC}.", "pregnancy_status": "For checks: Pregnant / Not Pregnant / No result.",
        "detail": "Result missing, recheck requested, or where the event was recorded."}),
    "ai_records": ("Artificial insemination (AI) records. Not embryo transfers; never counted in ET rates.", "one animal's AI cycle", {
        "ai_record_id": "AI-<n>.", "client_id": "Client, where named (Omar Riaz).", "animal_tag": f"Animal tag {REC}.",
        "protocol_start_date": "First treatment date.", "follicle_check_date": "Follicle check date (rows that follow the header).",
        "follicle_status_recorded": f"Dominant-follicle finding {REC}.", "follicle_size_mm": "Follicle size in mm.",
        "inseminated": "Yes when an insemination is recorded.", "insemination_date": "Date of AI.",
        "insemination_time": "Time of AI, where recorded.", "sire_recorded": f"Bull or straw {REC}.",
        "technician": "Technician.", "pregnancy_check_date": "Pregnancy check date.",
        "pregnancy_result_recorded": f"Result {REC}.", "pregnancy_status": "Pregnant / Not Pregnant / No result.",
        "body_weight_kg": "Body weight in kg.", "days_in_calf_recorded": "The sheet's DCC column (days carrying the calf).",
        "days_in_pregnancy_months": "The sheet's DIP(Month) column.", "days_in_pregnancy": "Days in pregnancy (Omar Riaz sheet).",
        "notes": "Notes, including where a value was found in another column."}),
    "ai_treatments": ("Each treatment step of an AI protocol.", "one treatment on one date", {
        "ai_treatment_id": "<ai_record_id>-T<step>.", "ai_record_id": "AI record.", "animal_tag": f"Tag {REC}.",
        "step": "Order.", "treatment_date": "Date.", "treatment_time": "Time, where recorded.", "treatment": f"Treatment {REC}."}),
    "client_orders": ("Client orders and their reported progress (Summary sheet and order sheets).", "one client's order", {
        "order_id": "ORD-<client>.", "client_id": "Client.", "client_name_recorded": f"Client name {REC} on the Summary sheet.",
        "summary_line": "Line number on the Summary sheet.",
        "pregnancies_required": "Pregnancies ordered (reported).", "first_pd_reported": "Pregnancies at the first check (reported).",
        "second_pd_reported": "Pregnancies at the second check (reported).", "remaining_reported": "Pregnancies still owed (reported).",
        "status_notes": f"Status notes {REC}.",
        "order_terms_recorded": "Order terms from the client's order sheet (who supplies donors and recipients, number ordered, received IDs)."}),
    "client_order_lines": ("The pairings and pregnancies within each order.", "one ordered pregnancy, or one dam × sire pairing with a quantity", {
        "order_line_id": "<order_id>-L<n>.", "order_id": "Order.", "client_id": "Client.",
        "line_type": "What the line is: one ordered pregnancy, a pairing with a quantity, a pending pairing, or a pairing status from a report.",
        "line_number": "Line number on the sheet.", "dam_recorded": f"Dam (donor) {REC}.", "sire_recorded": f"Sire {REC}.",
        "semen_type": "Semen type.", "quantity": "Units ordered or planned.", "status_recorded": f"Status {REC}.",
        "pregnancies_reported": "Pregnancies reported for this pairing.", "replacements_reported": "Replacements reported.",
        "aborted_reported": "Abortions reported.", "pending_reported": "Pending units reported.",
        "embryos_in_stock": "Embryos in stock for this pairing.", "et_date": "Transfer date, where filled in.",
        "recipient_tag": "Recipient, where filled in.", "days_in_pregnancy": "Days in pregnancy, where filled in.",
        "client_on_line": "Sub-client code on the line (e.g. WP, NM in the Palari report).",
        "transfer_id": "Matching transfer, where the line gives a date and recipient that match one.",
        "notes": "Notes."}),
    "client_pregnancy_reports": ("Pregnancy results as reported to clients, linked to the transfer register.", "one line of a client report", {
        "report_line_id": "RPT-<client>-<n>.", "report": "Report title.", "client_id": "Client.", "report_date": "Prepared-on date.",
        "line_number": "Line number.", "et_date": "Transfer date.", "recipient_tag": f"Recipient {REC}.",
        "donor_recorded": f"Donor {REC}.", "donor_breed_recorded": f"Donor breed {REC}.", "sire_recorded": f"Sire {REC}.",
        "client_on_line": "Sub-client code on the line.", "pc1_date": "First check date.",
        "pc1_result_recorded": f"First check {REC}.", "pc1_status": "Pregnant / Not Pregnant / No result.",
        "pc2_date": "Second check date.", "pc2_result_recorded": f"Second check {REC}.", "pc2_status": "Pregnant / Not Pregnant / No result.",
        "pregnancy_loss_recorded": "Abortion recorded in the report.", "calving_outcome_recorded": "Calved / Stillbirth.",
        "days_in_pregnancy": "Days in pregnancy.", "expected_calving_date": "Expected calving date.", "notes": "Notes.",
        "transfer_id": "Matching transfer (same date and recipient; never guessed between candidates).",
        "matches_transfer_record": "Yes, Differs, or No transfer found.",
        "differences": "What differs from the transfer register. Both versions are kept."}),
    "reported_summaries": ("Totals and summary tables written in the workbook. Reported figures, not individual records.", "one reported figure", {
        "summary_id": "SUM-<n>.", "report": "Which report or sheet.", "client_id": "Client, where the report is for one.",
        "report_date": "Prepared-on date.", "section": "Section of the report.", "measure": "What is measured.",
        "group": "Group (e.g. a session, a breed × sire pair).", "value": "Value as a number, where it is one.",
        "value_as_written": "Value exactly as written (percentages, totals rows).", "note": "Caveats (e.g. dates without a year)."}),
}

PURPOSE = {
    "Recipients Data": "Recipient treatment log: synchronisation cycles, CL checks, transfer and pregnancy check.",
    "Summary": "Client-wise order summary, plus a breakdown of IVF pregnancies.",
    "ET Data": "The embryo-transfer register: one row per transfer.",
    "Sardar Fahad ET": "Report for Sardar Fahad: stock and pairing table.",
    "Sheet28": "Untitled pairing plan (Sardar Fahad), with an AI section.",
    "Dawood": "Confirmed IVF pregnancy report for Mr. Dawood.",
    "Hamza Saeed": "Order sheet for Hamza Saeed.",
    "Waqas Palari Report": "Confirmed IVF pregnancy report for Palari Cattle, with pending pairings and a status table.",
    "Hamza Saeed Report": "Confirmed IVF pregnancy report for Hamza Saeed, with a status table.",
    "AK Breeder": "Order sheet for AK Breeder.",
    "AQ 7.6.26": "Confirmed IVF pregnancy report for AQ Cattle, with a summary by breed.",
    "Comparison": "ET session comparison (rates and abortions by session).",
    "Sheet31": "Pregnancy rate by donor breed and sire.",
    "Report for Eastern Dairy": "First OPU-IVF summary for Eastern Dairies.",
    "Easter Dairy 2 OPU": "Second OPU-IVF report for Eastern Dairies, one row per session.",
    "EasternET": "ET pregnancy report for Eastern Dairies.",
    "Nishat ET": "ET pregnancy report for Nishat.",
    "Ghani DairyIVF": "OPU-IVF report for Ghani Dairies, one row per session.",
    "GhaniET": "ET pregnancy report for Ghani Dairies.",
    "Matrix Dairy": "OPU-IVF report for Matrix Dairies, one row per session.",
    "Sheet34": "Detailed lab working sheet for the Matrix and Aziz Amin OPU sessions (no header row).",
    "Fahad": "Pairing plan for Sardar Fahad.",
    "Dawood- Pregnancy Record": "Pregnancy record for Mr. Dawood, with a pending-units table.",
    "Waleed": "ET summary for Waleed.",
    "Sheikh Wali": "Order sheet for Sheikh Wali.",
    "Dammam Cattle": "Order sheet for Dammam Cattle, with arrangement and received IDs.",
    "Zayyan cattle": "Order sheet for Zayyan Cattle.",
    "Umar co Muzammil YT": "Order sheet for Umar c/o Muzammil.",
    "Ibtesam": "Order sheet for Ibtisam ul Haq.",
    "Sarosh": "Order sheet for Sarosh.",
    "Ahmed Masood": "Order sheet for Ahmed Masood.",
    "Haroon Ishaq": "Order sheet for Haroon Ishaq.",
    "Muhammad Arsalan": "Order sheet for Muhammad Arsalan.",
    "Ghulam Mohyuddin": "Order sheet for Ghulam Mohyuddin.",
    "Ali Nasir": "Order sheet for Ali Nasir.",
    "AI Data": "Artificial insemination records (three layouts under one header).",
    "SFQ": "Pairing plan for Sardar Fahad (SFQ).",
    "Omar Riaz": "Artificial insemination records for Omar Riaz.",
}


def load(name):
    with open(OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


missing = []
md = ["# OVULITE data dictionary", "",
      "Every CSV in this folder, every column, what it means, how often it is filled, and an example. Generated by "
      "`_audit/write_docs.py` from the files themselves. Values marked *as written* are copied unchanged from the workbook; "
      "the others are cleaned or derived as described in DATA_VALIDATION_REPORT.md.", "",
      "Conventions: dates are `YYYY-MM-DD`; blank means not recorded (never zero); IDs are text. Files are UTF-8 CSV with a "
      "byte-order mark so Excel opens them correctly.", ""]
md.append("| File | One row is | Rows |")
md.append("|---|---|---|")
for name, (purpose, row_is, _) in DATASETS.items():
    md.append(f"| [`{name}.csv`](#{name}) | {row_is} | {len(load(name)):,} |")
for name, (purpose, row_is, cols) in DATASETS.items():
    rows = load(name)
    header = list(rows[0].keys()) if rows else []
    md += ["", f"## {name}", "", f"{purpose} One row = {row_is}. {len(rows):,} rows.", "",
           "| Column | Meaning | Filled | Example |", "|---|---|---|---|"]
    for col in header:
        if col not in cols:
            missing.append(f"{name}.{col}")
        filled = sum(1 for r in rows if r[col])
        example = next((r[col] for r in rows if r[col]), "")
        md.append(f"| `{col}` | {cols.get(col, '**undocumented**')} | {filled / len(rows):.0%} | {example[:40].replace('|', '/')} |")
    for col in cols:
        if col not in header:
            missing.append(f"{name}.{col} (described but not in the file)")
if missing:
    raise SystemExit("Columns without descriptions: " + ", ".join(missing))
(OUT / "DATA_DICTIONARY.md").write_text("\n".join(md) + "\n", encoding="utf-8")

cov = list(csv.DictReader(open(HERE / "sheet_coverage.csv", encoding="utf-8-sig")))
md = ["# Workbook coverage", "",
      "Every one of the 38 worksheets in `docs/dataset/ET Summary.ods`, what it holds, and where each non-empty row went. "
      "Generated by `_audit/write_docs.py` from `_audit/sheet_coverage.csv`; row-level detail is in `_audit/record_sources.csv`.", "",
      f"**{sum(int(c['rows_used']) for c in cov):,} of {sum(int(c['nonempty_rows']) for c in cov):,} non-empty rows are accounted for. "
      "None is unmapped** (`_audit/unmapped_rows.csv` is empty). A row is accounted for when a dataset uses it, or when it is a "
      "title, heading, column-heading or boilerplate line, which is stated.", "",
      "| # | Worksheet | What it holds | Non-empty rows | Where the rows went |", "|---|---|---|---|---|"]
for c in cov:
    if c["sheet"] not in PURPOSE:
        missing.append(f"sheet {c['sheet']}")
    md.append(f"| {c['sheet_number']} | {c['sheet']} | {PURPOSE.get(c['sheet'], '')} | {c['nonempty_rows']} | "
              f"{c['uses'].replace(' x', ' ×')} |")
if missing:
    raise SystemExit("Sheets without a purpose: " + ", ".join(missing))
md += ["", "## Kinds of sheet", "",
       "- **Individual records** (one row = one animal event): ET Data, Recipients Data, AI Data, Omar Riaz, and the per-session "
       "rows of Easter Dairy 2 OPU, Ghani DairyIVF, Matrix Dairy and Sheet34.",
       "- **Client reports** (views of transfers prepared for a client): Dawood, Dawood- Pregnancy Record, Waqas Palari Report, "
       "Hamza Saeed Report, AQ 7.6.26, EasternET, Nishat ET, GhaniET, Waleed. Their lines are linked to the transfer register "
       "and kept separately, so a transfer is never counted twice.",
       "- **Orders and plans**: Summary, the client order sheets, Sardar Fahad ET, Sheet28, Fahad, SFQ.",
       "- **Reported aggregates**: Comparison, Sheet31, the summary blocks of the lab reports and the Summary sheet's side block. "
       "These go to reported_summaries.csv and are never counted as individual procedures.", "",
       "## Sheets with unusual layouts", "",
       "- **ET Data**: two columns are headed 'Recipient ID' (the second holds the recipient's breed); two are headed 'Heat'.",
       "- **Sheet34**: no header row; column meanings were inferred by matching its rows to the Matrix Dairy sheet and are "
       "marked as inferred in DATA_DICTIONARY.md. Two columns are kept without a meaning.",
       "- **Matrix Dairy / Sheet34** describe the same sessions; they were merged into one session each, Sheet34's values kept "
       "where they disagree (listed in `_audit/recording_conflicts.csv`).",
       "- **AI Data**: three layouts under one header (see DATA_VALIDATION_REPORT.md).",
       "- **Comparison**: dates written without a year ('26 Oct'); kept as written.",
       "- **Waleed**: the column headed 'DIM' holds the transfer date, written month/day/year.", ""]
(OUT / "WORKBOOK_COVERAGE.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("DATA_DICTIONARY.md and WORKBOOK_COVERAGE.md written")
