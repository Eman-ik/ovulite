# OVULITE_DATASETS import: dry run (offline, no database)

Generated 2026-11-23T01:12:49 by `backend/scripts/import_ovulite_datasets.py`.

No database was opened. Every planned row was checked against the SQLAlchemy model metadata: required columns, types, string lengths, numeric precision, CHECK lists, references between planned rows, and unique keys within the plan. Rows that already exist in a database can only be counted by a database dry run.

**Validation:** 0 errors, 3 warnings. The plan can be inserted as it stands.

## Source

Workbook `docs/dataset/ET Summary.ods` sha256 `71266101434f33752958cb44ed6df727c2def6c8e7ebf4174282fff4af702c4e`.

| File | Rows | sha256 (first 16) |
|---|---:|---|
| ai_records.csv | 57 | `c5a0fa5359d8bb32` |
| ai_treatments.csv | 201 | `9a7347a639a87a0d` |
| animals.csv | 1057 | `0f7b25ab6ea7c3a3` |
| client_order_lines.csv | 379 | `1bf978ff10bca0f7` |
| client_orders.csv | 20 | `eb87cfc22566d55a` |
| client_pregnancy_reports.csv | 189 | `9b1e4bdb686a1f8a` |
| clients.csv | 35 | `5e6764f09a979462` |
| donors.csv | 385 | `5c28696ff6bf2258` |
| embryo_transfers.csv | 931 | `ec27c1b989dfe172` |
| embryos.csv | 931 | `c47f31111f04efa0` |
| farms.csv | 11 | `66081d3bbe8dfde5` |
| ivf_lab_batches.csv | 163 | `4f7d6bcdd790c3c2` |
| opu_session_donors.csv | 410 | `35c598db1998d274` |
| opu_sessions.csv | 274 | `40433c102c1eb161` |
| pregnancy_followups.csv | 1205 | `1a1a760a383dad92` |
| recipient_treatment_cycles.csv | 1351 | `ad337f61dd72b7c9` |
| recipient_treatments.csv | 4375 | `b18b70bf582f0a7f` |
| recipients.csv | 629 | `872d24ea84620a52` |
| reported_summaries.csv | 139 | `aa6c62be743e26b7` |
| sires.csv | 43 | `c2aaa99886d28c9d` |

## Rows by table

| Table | Planned | Source |
|---|---:|---|
| `intake_batches` | 1 | One row per distinct set of CSVs (manifest checksum); raw_csv holds the manifest. |
| `clients` | 35 | clients.csv, names as recorded (migration 023). Clients that may be another client stay separate rows. |
| `laboratories` | 11 | farms.csv. DayZee Farms is the laboratory; every other farm is a Farm site; client_id is the client that owns it (clients.csv). |
| `technicians` | 7 | ET technicians (embryo_transfers.et_technician) and the OPU technician of lab sessions. |
| `protocols` | 6 | embryo_transfers.protocol, names as recorded. |
| `sires` | 43 | sires.csv, names as recorded. Possible duplicates are noted, never merged. |
| `donors` | 385 | donors.csv. A lab donor's farm is its farm_location (migration 045); the tag is as written. |
| `recipients` | 629 | recipients.csv; laboratory_id is the farm site. |
| `client_orders` | 20 | client_orders.csv (migration 025). The state is the sheet's (Completed, New Order, otherwise In progress), its words kept; the sheet's figures are reported, never progress. |
| `client_order_lines` | 379 | client_order_lines.csv: pairings and single ordered pregnancies; a transfer the line names links to it (et_transfers.order_line_id). |
| `opu_sessions` | 272 | opu_sessions.csv, sessions with a date, single-donor and pooled (migration 021, DEC-94). |
| `opu_session_donors` | 270 | opu_session_donors.csv, the donors of each pooled session in the order recorded; a single-donor session gets its row from the session. |
| `ivf_batches` | 161 | ivf_lab_batches.csv, for lab sessions imported above. |
| `embryos` | 931 | embryos.csv, one per transfer; status Transferred. |
| `et_transfers` | 931 | embryo_transfers.csv. pc1/pc2 keep the recorded words (Open = not pregnant). |
| `transfer_provenance` | 931 | Workbook row of each transfer (ET Data sheet). |
| `case_metadata` | 931 | Values with no column, as recorded, plus review flags. |
| `pregnancy_checks` | 959 | Dated first and second checks. A recorded abortion at the second check is 'Lost'. |
| `calving_records` | 23 | Losses (outcome Abortion) and calvings the register records; without a date when it gives none (date_basis not_recorded, migration 022). No date is estimated. |
| `recipient_evaluations` | 1301 | CL checks from recipient_treatment_cycles.csv. |
| `synchronization_enrollments` | 764 | Treatment cycles linked to a transfer; protocol from that transfer. |
| `protocol_logs` | 2551 | recipient_treatments.csv steps of the enrolled cycles. |
| `insemination_cycles` | 38 | ai_records.csv (migration 024). Decision Inseminated only where an insemination is recorded, otherwise Not recorded; the cycles the owner removed are held back. |
| `insemination_treatments` | 120 | ai_treatments.csv, the protocol steps of the cycles imported. |
| `insemination_checks` | 19 | The pregnancy result of a cycle, where recorded (Open = not pregnant); no date is estimated. |
| `reported_figures` | 328 | client_pregnancy_reports.csv and reported_summaries.csv (migration 046, FR2.50): each line and figure as the client report or summary sheet wrote it, with its client and the transfer it describes; never counted. |

## Validation

No schema errors.

CHECK constraints not evaluated offline (the database still enforces them): `sires`: (CASE WHEN status = 'Active' THEN 1 WHEN status_date IS NOT NULL AND status_reason IS NOT NULL THEN 1 ELSE 0 END) = 1; `donors`: (CASE WHEN status = 'Active' THEN 1 WHEN status_date IS NOT NULL AND status_reason IS NOT NULL THEN 1 ELSE 0 END) = 1; `recipients`: (CASE WHEN status = 'Active' THEN 1 WHEN status_date IS NOT NULL AND status_reason IS NOT NULL THEN 1 ELSE 0 END) = 1; `client_orders`: status <> 'Cancelled' OR cancel_reason IS NOT NULL, CASE WHEN delivered_basis = 'Days after' THEN delivered_min_days IS NOT NULL AND delivered_min_days BETWEEN 1 AND 300 ELSE delivered_min_days IS NULL END; `client_order_lines`: CASE WHEN sorted_sex IN ('Female', 'Male') THEN semen_type = 'Sexed' WHEN sorted_sex = 'Not sorted' THEN semen_type = 'Conventional' ELSE true END; `ivf_batches`: CASE WHEN sorted_sex IN ('Female', 'Male') THEN semen_type = 'Sexed' WHEN sorted_sex = 'Not sorted' THEN semen_type = 'Conventional' ELSE true END; `embryos`: CASE WHEN origin = 'IVF' THEN ivf_batch_id IS NOT NULL WHEN origin IN ('MOET', 'Brought in') THEN ivf_batch_id IS NULL ELSE true END; `et_transfers`: (follow_up_lost_on IS NULL) = (follow_up_lost_reason IS NULL); `transfer_provenance`: source_type <> 'synthetic_demo'; `case_metadata`: source_type <> 'synthetic_demo'; `calving_records`: CASE WHEN calf_count = 2 THEN TRUE ELSE second_calf_sex IS NULL AND second_calf_outcome IS NULL AND second_calf_weight_kg IS NULL END, (calving_date IS NOT NULL) = (date_basis = 'recorded'); `synchronization_enrollments`: CASE WHEN outcome IN ('Not transferred', 'Cancelled') THEN outcome_reason IS NOT NULL ELSE 1 = 1 END, CASE WHEN outcome IS NULL THEN status = 'Active' WHEN outcome = 'Cancelled' THEN status = 'Withdrawn' ELSE status = 'Completed' END; `insemination_cycles`: (decision = 'Inseminated') = (insemination_date IS NOT NULL), CASE WHEN sorted_sex IN ('Female', 'Male') THEN semen_type = 'Sexed' WHEN sorted_sex = 'Not sorted' THEN semen_type = 'Conventional' ELSE true END.

**API-rule warnings (3).** These rows insert, but the transfer API would refuse them if entered by hand. They are recorded values, kept as written.

| Field | Rule | Transfers |
|---|---|---|
| record | API rule: blastocysts cannot exceed cleaved_embryos | 1: IVF-EASTERN-20260404-04 |
| record | API rule: cleaved_embryos cannot exceed oocytes_used | 2: IVF-EASTERN-20260404-07, IVF-EASTERN-20260404-15 |

## Held back

Records with no honest place in the current schema. Nothing here is lost: it stays in the CSVs, and `import_*_report.json` lists every record.

| Dataset | Reason | Records |
|---|---|---:|
| ai_records | Removed on the owner's answer (…): no technician, sire or result, and no other record of the same cow that day. | 19 |
| ai_treatments | Removed on the owner's answer (…): no technician, sire or result, and no other record of the same cow that day. | 81 |
| animals | Index of donors and recipients; both are imported from their own files. | 1057 |
| ivf_lab_batches | Its OPU session <record> is held back. | 2 |
| opu_sessions | No OPU date recorded; opu_sessions.opu_date is required. | 2 |
| pregnancy_followups | Its checks, losses and calvings are imported from the transfer columns. | 1205 |
| recipient_treatment_cycles | Same recipient evaluations key as <record>; kept once. | 3 |
| recipient_treatments | Cycle <record> is not enrolled (…). | 1824 |
| synchronization_enrollments | Not linked to a transfer, so its protocol is unknown (…). | 576 |
| synchronization_enrollments | Linked transfer has no protocol, or the cycle has no start date; both are required. | 11 |

## Open questions carried into the import

Each is a review flag with status "awaiting veterinary confirmation". None was merged, reclassified or resolved by the importer. Every one is a record in `review_flags` (the review queue): a transfer's on the transfer (also in `case_metadata.data.review_flags`, migration 032), the others on the sire, donor, client, client-report line or lab sheet they concern (Phase 4b, FR2.48).

| Flag | Count | How it is kept |
|---|---:|---|
| `possible_duplicate_sire` | 18 | Sire names that may be one bull. Kept as separate sires; noted on each. |
| `recorded_differently` | 79 | A value recorded differently in two places. The dataset's choice is imported; both recordings are in the notes or case metadata. |
| `donor_code_not_one_to_one` | 2 | Register donor code that pairs with more than one lab tag. Not linked. |
| `order_line_unlinked` | 32 | Order line that records a transfer or reports pregnancies but names no transfer (FR2.59). Not linked; its figures stay reported, never counted. |
| `ambiguous_client` | 6 | Client names that may be another client or two clients. Kept as recorded on the transfer. |
| `client_report_differs` | 47 | Client report line differs from the transfer register. The register is imported; the difference is on the transfer's case metadata. |
| `pc1_pregnant_pc2_open` | 46 | Pregnant at PC1, not pregnant at PC2. Imported as recorded (PC2 Open); no loss or abortion row is created. |
| `treatment_cycle_unlinked` | 32 | Treatment cycle marked transferred that links to no transfer, or to two. |
| `client_report_unmatched` | 2 | Client report line that matches no transfer. Not imported. |
| `lab_sheets_disagree` | 57 | Two lab sheets give different counts for one session (pooled sessions, held back). |

## Values kept only in case metadata

| Table it could not go to | Why | Records |
|---|---|---:|
| pregnancy_checks | Second check dated but no result recorded; no check row. | 39 |
| pregnancy_checks | First check dated but no result recorded; no check row. | 8 |

## Files not imported

- `animals.csv`: Index of donors and recipients; both are imported from their own files.
- `pregnancy_followups.csv`: Its checks, losses and calvings are imported from the transfer columns.
