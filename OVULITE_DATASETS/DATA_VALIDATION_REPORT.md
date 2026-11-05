# Data validation report

Source: `docs/dataset/ET Summary.ods` (38 worksheets), SHA-256 `71266101434f33752958cb44ed6df727c2def6c8e7ebf4174282fff4af702c4e`,
checked before and after the build: **unchanged**. No database was read or written.

Built by `_audit/build_datasets.py` and checked by `_audit/validate_datasets.py` on 2026-11-05: **80 checks, all passed**
(`_audit/validation_results.txt`). Both scripts can be re-run at any time.

## 1. Record counts

| Source | Records in the workbook | Exported to | Rows | Duplicates removed |
|---|---|---|---|---|
| ET Data | 931 transfers | embryo_transfers.csv, embryos.csv | 931, 931 | 0 |
| ET Data (PC1, PC2, losses, calvings) | — | pregnancy_followups.csv | 1,205 | 0 |
| Recipients Data | 1,351 treatment cycles | recipient_treatment_cycles.csv | 1,351 | 0 |
| Recipients Data (treatment steps) | up to 4 per cycle | recipient_treatments.csv | 4,375 | 0 |
| AI Data + Omar Riaz | 57 + 2 | ai_records.csv / ai_treatments.csv | 57 / 201 | 0 (the 2 Omar Riaz rows repeat inseminations in AI Data, so they are linked to those records, and what they add is kept) |
| Easter Dairy 2 OPU, Ghani DairyIVF, Matrix Dairy, Sheet34 | 24 + 51 + 89 + 89 session rows | opu_sessions.csv (lab), ivf_lab_batches.csv | 163, 163 | 0 (Matrix Dairy and Sheet34 rows describing the same session were combined, not dropped) |
| ET Data (donor + OPU date) | — | opu_sessions.csv (from transfers) | 111 | — |
| 9 client pregnancy reports | 189 report lines | client_pregnancy_reports.csv | 189 | 0 |
| Summary + 17 order and plan sheets | 20 orders, 379 lines | client_orders.csv, client_order_lines.csv | 20, 379 | 0 |
| Summary blocks, Comparison, Sheet31, report totals | 139 figures | reported_summaries.csv | 139 | 0 |
| Derived registers | — | farms, clients, animals, recipients, donors, sires, opu_session_donors | 11, 35, 1,057, 629, 385, 43, 410 | — |

**3,481 of 3,481 non-empty workbook rows are accounted for** (`WORKBOOK_COVERAGE.md`); `_audit/unmapped_rows.csv` is empty.

## 2. Duplicates

Rule applied: two records are duplicates only if every comparable clinical field matches (IDs and technical fields
ignored). If one field differs, both are kept.

- **0 exact duplicates** in embryo_transfers, recipient_treatment_cycles, ai_records and client_pregnancy_reports.
  Nothing was removed.
- Three apparent duplicates in ET Data (same recipient tag and date: tags 4, 8 and 13 on 24 Mar 2026) are **different
  animals**: one of each pair is at Model Cattle Farm, the other at Zayyan Cattle Farm, with different donors and sires.
  Recipients are identified by farm + tag, so both are kept.
- Repeated recipient IDs across dates are separate transfer attempts and are kept.

## 3. Relationships

All 26 foreign-key links resolve (no orphan IDs). `animals.csv` equals recipients + donors + sires exactly.

| Link | Linked | Not linked |
|---|---|---|
| Treatment cycles marked transferred → transfers | 775 of 807 | 27 have no transfer with that recipient and date; 5 match two transfers (the shared tags above) and are left unresolved |
| Client report lines → transfers | 187 of 189 | 2 Waleed lines (no transfer with that date and recipient) |
| Client report lines that agree with the register | 140 | 47 differ (below) |
| Order lines → transfers | 13 | the rest are plans without a date or recipient |
| Transfers → OPU session | 418 of 931 | 512 do not record an OPU date; 1 records a date but no donor |

## 4. Pregnancy outcomes

| Recorded at PC1 | Transfers | `pregnancy_status` |
|---|---|---|
| Open | 656 | Not Pregnant |
| Pregnant | 263 | Pregnant |
| (blank) | 8 | No result |
| Recheck | 4 | No result |

- No recorded negative was converted to `No result`; no blank was converted to `Not Pregnant` (checked in every file).
- **13 pregnancy losses** are recorded (abortion at 118–231 days, one fetal death at 200 days, one abortion written in
  the expected-calving cell as 'Abort 6/23/2026'). All 13 keep `pregnancy_status = Pregnant`; the loss is in
  `pregnancy_loss` / `pregnancy_loss_recorded` and `pregnancy_followups.csv`.
- **10 calvings** (8 calved, 2 stillbirths) are in `calving_outcome`.
- **46 transfers were pregnant at PC1 and not pregnant at PC2.** They are flagged in `followup_conflict`, not changed.
  44 have no abortion written anywhere: a loss between checks. The other 2 (ET-0278, ET-0366) have an abortion written
  in the status column with no date ('Abort at 167 Day', 'Abort at 150 Day'), so they are also among the 13 losses
  above; their flag says so. None of the 46 is classified as a loss until the veterinary team confirms.
- In the treatment log, 'Aborted' (8) is shown as `Pregnant` with the abort date, because an abortion means the
  pregnancy had been confirmed.

## 5. Values corrected (1,258, every one in `_audit/value_corrections.csv`)

| Correction | Count |
|---|---|
| Breed spelling standardised (e.g. 'Holstien Fresian' → Holstein Friesian, 'G.Brah'/'GBR' → Grey Brahman, 'Breford' → Braford) | 692 |
| Semen type standardised ('Sex' → Sexed; 'Sexed Female', 'Pre-Sorted for Female' → Sexed (female); 'COnventional' → Conventional) | 151 |
| Sire breed typed in the SIRE BW EPD column; moved to sire breed | 108 |
| Small numbers stored as dates (shown as 1/29/1900 etc.) in the treatment log's pregnancy-check date; left blank | 83 |
| Dates typed as text ('14/4 2025', '13/04/26'); read as day/month/year (Waleed: month/day/year) | 53 |
| 'No' in the CL-size column; left blank | 49 |
| Spreadsheet errors (#VALUE!) in lab cleavage rates; left blank | 40 |
| Farm name typed in the semen-type column (Zayyan and Wali rows); semen type not recorded | 32 |
| AI Data rows in other layouts (sire, technician, AI time, follicle size and result found in other columns) | 35 |
| Two embryo stages written for one transfer ('6,7'); kept as written | 6 |
| Unrecognisable dates ('AI', 'Natural', names in date columns); left blank | 5 |
| One abortion in the expected-calving cell; recorded as a loss | 1 |
| Two cleavage rates above 100 % (1.68, 1.2); left blank, counts kept | 2 |
| One ET date with the year 3036; left blank | 1 |

Identifiers were read from the text the workbook displays: **86 donor tags had been stored as dates** (tag '2/4' as
2025-02-04, '04-08' as 2025-04-08). They are output as written.

The 81 pregnancy-check cells showing 1/29/1900 most likely mean "checked 29 days after transfer". That is an
interpretation, so no date was computed from them.

## 6. Recordings that disagree (189, all in `_audit/recording_conflicts.csv`; both versions kept)

| Topic | Count |
|---|---|
| Recipient recorded with different breeds across transfers (most frequent kept in recipients.csv) | 62 |
| Client report vs transfer register (PC2 result 25, abortion only in the report 11, donor code vs tag 15) | 51 |
| Lab sheets disagree (Matrix Dairy vs Sheet34: mostly day-7 and day-8 counts; Sheet34 kept) | 57 |
| Treatment log vs transfer register pregnancy result | 17 |
| Donor code pairs with more than one lab tag (left unresolved) | 2 |

## 7. Numbers and units

All checked ranges pass: CL size 5–50 mm, weights 100–900 kg, body condition score 1–5, embryo grade 1–4, days in
pregnancy 0–300, days to follow-up 0–320, follicle size 3–30 mm, cleavage rate 0–1, oocyte and embryo counts
non-negative, and cleaved never exceeds oocytes in culture. Units are in the column names (`_mm`, `_kg`) or in
DATA_DICTIONARY.md. Rates are fractions (0.643, not 64.3).

## 8. Format

- No JSON, raw-row or extraction columns (`source_cells_json`, `source_row`, `source_sheet`, `link_status`, `raw_data`,
  `row_array`) and no JSON-like cells. Provenance is only in `_audit/record_sources.csv`.
- Every CSV is UTF-8 with a byte-order mark, rectangular, with no cell starting with a formula character.
- **Excel note:** 17 animal tags look like dates to Excel (e.g. '04-04', '2/4', '17/1'). Double-clicking a CSV lets Excel
  turn them into dates *in the open sheet* (the file is unaffected). To keep them as written, use Data → From Text/CSV and
  set the `tag`, `donor_tag` and `recipient_tag` columns to Text.

## 9. What could not be structured reliably

- **Embryo identity.** The workbook has no laboratory embryo IDs; the treatment log's EmbID is a repeating position
  number (1–17). Embryos are identified by the transfer that used them.
- **Lab sessions → transfers** for client farms: the transfer register's donor codes (EHF1, GHF2, N2HF8) and the lab
  reports' ear tags pair one-to-one only twice. No session-to-transfer link is drawn.
- **Sire identity across spellings**: 43 names kept separate; 18 have likely matches in `possibly_same_as` to confirm.
- **Sheet34 columns** have no header. Oocyte, cleavage and embryo columns were identified by matching rows to the Matrix
  Dairy sheet; two columns (an unlabelled count and column H) are kept without a meaning.
- **Comparison sheet dates** have no year ('26 Oct'); the spreadsheet stored them as 2026, which conflicts with the
  transfers of Oct–Dec 2025. Kept as written, no year assigned.
- **Fetal sexing** (ET Data) is empty in every row and was not exported.
- **Ambiguous clients**: 'Haroon+Ahmad', 'Ghulam+Haroon', 'Ahmad', 'Braford', 'Dayzee Fahad', 'Faizan (Maidan)' are kept
  as recorded. Palari's sub-client codes (WP, NM, AH, JA, Replacement) are kept on the line.
- **Reported totals** (Summary, report total rows, Comparison, Sheet31) are kept as reported and not reconciled with the
  records; see DASHBOARD_METRICS.md.
