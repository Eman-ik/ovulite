# OVULITE_DATASETS import: dry run against a database

Generated 2026-10-30T19:57:46 by `backend/scripts/import_ovulite_datasets.py`.

Database: `postgresql://ovulite_dev:***@127.0.0.1:55460/ovulite_dev` · organization: `Ovulite Default Organization (ovulite-default, id 1)`.
The dry run applied the plan inside a transaction and rolled it back; nothing was kept.

**Validation:** 0 errors, 0 warnings. The plan can be inserted as it stands.

## Source

Workbook `docs/dataset/ET Summary.ods` sha256 `71266101434f33752958cb44ed6df727c2def6c8e7ebf4174282fff4af702c4e`.

| File | Rows | sha256 (first 16) |
|---|---:|---|
| ai_records.csv | 59 | `b471c426038ba01b` |
| ai_treatments.csv | 201 | `9a7347a639a87a0d` |
| animals.csv | 1057 | `0f7b25ab6ea7c3a3` |
| client_order_lines.csv | 379 | `1bf978ff10bca0f7` |
| client_orders.csv | 20 | `eb87cfc22566d55a` |
| client_pregnancy_reports.csv | 189 | `9b1e4bdb686a1f8a` |
| clients.csv | 35 | `5e6764f09a979462` |
| donors.csv | 385 | `5c28696ff6bf2258` |
| embryo_transfers.csv | 931 | `089280a82f8dad2f` |
| embryos.csv | 931 | `c47f31111f04efa0` |
| farms.csv | 11 | `66081d3bbe8dfde5` |
| ivf_lab_batches.csv | 163 | `4f7d6bcdd790c3c2` |
| opu_session_donors.csv | 410 | `35c598db1998d274` |
| opu_sessions.csv | 274 | `40433c102c1eb161` |
| pregnancy_followups.csv | 1205 | `db7d2e75a1559eaa` |
| recipient_treatment_cycles.csv | 1351 | `93c2f1e11d51ced9` |
| recipient_treatments.csv | 4375 | `b18b70bf582f0a7f` |
| recipients.csv | 629 | `872d24ea84620a52` |
| reported_summaries.csv | 139 | `aa6c62be743e26b7` |
| sires.csv | 43 | `c2aaa99886d28c9d` |

## Rows by table

| Table | Planned | Inserted | Already present | Filled | Skipped | Source |
|---|---:|---:|---:|---:|---:|---|
| `intake_batches` | 1 | 1 | 0 | 0 | 0 | One row per distinct set of CSVs (manifest checksum); raw_csv holds the manifest. |
| `laboratories` | 11 | 11 | 0 | 0 | 0 | farms.csv. DayZee Farms is the laboratory; every other farm is a Farm site. |
| `technicians` | 7 | 7 | 0 | 0 | 0 | ET technicians (embryo_transfers.et_technician) and the OPU technician of lab sessions. |
| `protocols` | 6 | 6 | 0 | 0 | 0 | embryo_transfers.protocol, names as recorded. |
| `sires` | 43 | 43 | 0 | 0 | 0 | sires.csv, names as recorded. Possible duplicates are noted, never merged. |
| `donors` | 385 | 385 | 0 | 0 | 0 | donors.csv. Lab donors carry their farm in tag_id because donors has no farm column. |
| `recipients` | 629 | 629 | 0 | 0 | 0 | recipients.csv; laboratory_id is the farm site. |
| `opu_sessions` | 137 | 137 | 0 | 0 | 0 | opu_sessions.csv, single-donor sessions with a date. Pooled sessions are held back. |
| `ivf_batches` | 27 | 27 | 0 | 0 | 0 | ivf_lab_batches.csv, for lab sessions imported above. |
| `embryos` | 931 | 931 | 0 | 0 | 0 | embryos.csv, one per transfer; status Transferred. |
| `et_transfers` | 931 | 931 | 0 | 0 | 0 | embryo_transfers.csv. pc1/pc2 keep the recorded words (Open = not pregnant). |
| `transfer_provenance` | 931 | 931 | 0 | 0 | 0 | Workbook row of each transfer (ET Data sheet). |
| `case_metadata` | 931 | 931 | 0 | 0 | 0 | Values with no column, as recorded, plus review flags. |
| `pregnancy_checks` | 959 | 959 | 0 | 0 | 0 | Dated first and second checks. A recorded abortion at the second check is 'Lost'. |
| `calving_records` | 1 | 1 | 0 | 0 | 0 | Only losses the register records with a date (outcome Abortion). |
| `recipient_evaluations` | 1301 | 1301 | 0 | 0 | 0 | CL checks from recipient_treatment_cycles.csv. |
| `synchronization_enrollments` | 764 | 764 | 0 | 0 | 0 | Treatment cycles linked to a transfer; protocol from that transfer. |
| `protocol_logs` | 2551 | 2551 | 0 | 0 | 0 | recipient_treatments.csv steps of the enrolled cycles. |

## Validation

No schema errors.

## Held back

Records with no honest place in the current schema. Nothing here is lost: it stays in the CSVs, and `import_*_report.json` lists every record.

| Dataset | Reason | Records |
|---|---|---:|
| ai_records | No artificial insemination table. | 59 |
| ai_treatments | No artificial insemination table. | 201 |
| animals | Index of donors and recipients; both are imported from their own files. | 1057 |
| client_order_lines | No order table. | 379 |
| client_orders | No order table. | 20 |
| client_pregnancy_reports | No report table. Lines that differ from the register are flagged on the transfer. | 189 |
| clients | No client table. The client is kept on each transfer's case metadata as recorded. | 35 |
| ivf_lab_batches | Its OPU session <record> is held back. | 136 |
| opu_session_donors | Used to tell single-donor sessions from pooled ones. | 410 |
| opu_sessions | Pooled session (…); opu_sessions.donor_id holds a single donor. | 135 |
| opu_sessions | No OPU date recorded; opu_sessions.opu_date is required. | 2 |
| pregnancy_followups | Its checks, losses and calvings are imported from the transfer columns. | 1205 |
| recipient_treatment_cycles | Same recipient evaluations key as <record>; kept once. | 3 |
| recipient_treatments | Cycle <record> is not enrolled (…). | 1824 |
| reported_summaries | Figures typed into client reports; no table, and they are not observations. | 139 |
| synchronization_enrollments | Not linked to a transfer, so its protocol is unknown (…). | 576 |
| synchronization_enrollments | Linked transfer has no protocol, or the cycle has no start date; both are required. | 11 |

## Open questions carried into the import

Each is a review flag with status "awaiting veterinary confirmation". None was merged, reclassified or resolved by the importer. Transfer-level flags are in `case_metadata.data.review_flags`; sire, donor and recipient flags are in the record's notes.

| Flag | Count | How it is kept |
|---|---:|---|
| `possible_duplicate_sire` | 18 | Sire names that may be one bull. Kept as separate sires; noted on each. |
| `recorded_differently` | 79 | A value recorded differently in two places. The dataset's choice is imported; both recordings are in the notes or case metadata. |
| `donor_code_not_one_to_one` | 2 | Register donor code that pairs with more than one lab tag. Not linked. |
| `ambiguous_client` | 6 | Client names that may be another client or two clients. Kept as recorded on the transfer. |
| `client_report_differs` | 47 | Client report line differs from the transfer register. The register is imported; the difference is on the transfer's case metadata. |
| `pc1_pregnant_pc2_open` | 46 | Pregnant at PC1, not pregnant at PC2. Imported as recorded (PC2 Open); no loss or abortion row is created. |
| `treatment_cycle_unlinked` | 32 | Treatment cycle marked transferred that links to no transfer, or to two. |
| `client_report_unmatched` | 2 | Client report line that matches no transfer. Not imported. |
| `lab_sheets_disagree` | 57 | Two lab sheets give different counts for one session (pooled sessions, held back). |

## Differences from rows already in the database

None.

## Values the database stores rounded

10 recorded values have more decimal places than their column holds. They are stored rounded; the value as written is kept in `case_metadata.data`. Widening a column is a schema change.

| Table | Record | Column | Recorded | Stored |
|---|---|---|---|---|
| et_transfers | ET-0150 | cl_measure_mm | 10.25 | 10.3 |
| et_transfers | ET-0170 | cl_measure_mm | 16.75 | 16.8 |
| et_transfers | ET-0173 | cl_measure_mm | 15.75 | 15.8 |
| et_transfers | ET-0176 | cl_measure_mm | 10.37 | 10.4 |
| et_transfers | ET-0181 | cl_measure_mm | 15.45 | 15.5 |
| et_transfers | ET-0184 | cl_measure_mm | 13.75 | 13.8 |
| et_transfers | ET-0189 | cl_measure_mm | 8.15 | 8.2 |
| et_transfers | ET-0195 | cl_measure_mm | 12.35 | 12.4 |
| et_transfers | ET-0196 | cl_measure_mm | 14.45 | 14.5 |
| et_transfers | ET-0264 | cl_measure_mm | 13.25 | 13.3 |

## Values kept only in case metadata

| Table it could not go to | Why | Records |
|---|---|---:|
| pregnancy_checks | Second check dated but no result recorded; no check row. | 39 |
| calving_records | Pregnancy loss with no loss date, found at a dated second check, imported as a 'Lost' check; the recorded text is in case metadata (…). | 10 |
| calving_records | Outcome 'Calved' recorded with no date; kept in case metadata (…). | 8 |
| pregnancy_checks | First check dated but no result recorded; no check row. | 8 |
| calving_records | Outcome 'Stillbirth' recorded with no date; kept in case metadata (…). | 2 |
| calving_records | Pregnancy loss with no loss date, written in the status column only (…); the recorded text is in case metadata (…). | 2 |

## Files not imported

- `animals.csv`: Index of donors and recipients; both are imported from their own files.
- `clients.csv`: No client table. The client is kept on each transfer's case metadata as recorded.
- `client_orders.csv`: No order table.
- `client_order_lines.csv`: No order table.
- `client_pregnancy_reports.csv`: No report table. Lines that differ from the register are flagged on the transfer.
- `reported_summaries.csv`: Figures typed into client reports; no table, and they are not observations.
- `ai_records.csv`: No artificial insemination table.
- `ai_treatments.csv`: No artificial insemination table.
- `opu_session_donors.csv`: Used to tell single-donor sessions from pooled ones.
- `pregnancy_followups.csv`: Its checks, losses and calvings are imported from the transfer columns.
