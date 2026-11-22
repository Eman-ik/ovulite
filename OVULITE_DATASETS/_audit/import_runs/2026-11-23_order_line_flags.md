# OVULITE_DATASETS import: committed

Generated 2026-11-23T01:12:39 by `backend/scripts/import_ovulite_datasets.py`.

Database: `postgresql://ovulite_dev:***@127.0.0.1:15460/ovulite_dev` · organization: `Ovulite Default Organization (ovulite-default, id 1)`.
The transaction was committed.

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

| Table | Planned | Inserted | Already present | Filled | Skipped | Source |
|---|---:|---:|---:|---:|---:|---|
| `intake_batches` | 1 | 0 | 1 | 0 | 0 | One row per distinct set of CSVs (manifest checksum); raw_csv holds the manifest. |
| `clients` | 35 | 0 | 35 | 0 | 0 | clients.csv, names as recorded (migration 023). Clients that may be another client stay separate rows. |
| `laboratories` | 11 | 0 | 11 | 0 | 0 | farms.csv. DayZee Farms is the laboratory; every other farm is a Farm site; client_id is the client that owns it (clients.csv). |
| `technicians` | 7 | 0 | 7 | 0 | 0 | ET technicians (embryo_transfers.et_technician) and the OPU technician of lab sessions. |
| `protocols` | 6 | 0 | 6 | 0 | 0 | embryo_transfers.protocol, names as recorded. |
| `sires` | 43 | 0 | 43 | 0 | 0 | sires.csv, names as recorded. Possible duplicates are noted, never merged. |
| `donors` | 385 | 0 | 385 | 0 | 0 | donors.csv. A lab donor's farm is its farm_location (migration 045); the tag is as written. |
| `recipients` | 629 | 0 | 629 | 0 | 0 | recipients.csv; laboratory_id is the farm site. |
| `client_orders` | 20 | 0 | 20 | 0 | 0 | client_orders.csv (migration 025). The state is the sheet's (Completed, New Order, otherwise In progress), its words kept; the sheet's figures are reported, never progress. |
| `client_order_lines` | 379 | 0 | 379 | 0 | 0 | client_order_lines.csv: pairings and single ordered pregnancies; a transfer the line names links to it (et_transfers.order_line_id). |
| `opu_sessions` | 272 | 0 | 272 | 0 | 0 | opu_sessions.csv, sessions with a date, single-donor and pooled (migration 021, DEC-94). |
| `opu_session_donors` | 270 | 0 | 270 | 0 | 0 | opu_session_donors.csv, the donors of each pooled session in the order recorded; a single-donor session gets its row from the session. |
| `ivf_batches` | 161 | 0 | 161 | 0 | 0 | ivf_lab_batches.csv, for lab sessions imported above. |
| `embryos` | 931 | 0 | 931 | 0 | 0 | embryos.csv, one per transfer; status Transferred. |
| `et_transfers` | 931 | 0 | 931 | 0 | 0 | embryo_transfers.csv. pc1/pc2 keep the recorded words (Open = not pregnant). |
| `transfer_provenance` | 931 | 0 | 931 | 0 | 0 | Workbook row of each transfer (ET Data sheet). |
| `case_metadata` | 931 | 0 | 931 | 0 | 0 | Values with no column, as recorded, plus review flags. |
| `pregnancy_checks` | 959 | 0 | 959 | 0 | 0 | Dated first and second checks. A recorded abortion at the second check is 'Lost'. |
| `calving_records` | 23 | 0 | 23 | 0 | 0 | Losses (outcome Abortion) and calvings the register records; without a date when it gives none (date_basis not_recorded, migration 022). No date is estimated. |
| `recipient_evaluations` | 1301 | 0 | 1301 | 0 | 0 | CL checks from recipient_treatment_cycles.csv. |
| `synchronization_enrollments` | 764 | 0 | 764 | 0 | 0 | Treatment cycles linked to a transfer; protocol from that transfer. |
| `protocol_logs` | 2551 | 0 | 2551 | 0 | 0 | recipient_treatments.csv steps of the enrolled cycles. |
| `insemination_cycles` | 38 | 0 | 38 | 0 | 0 | ai_records.csv (migration 024). Decision Inseminated only where an insemination is recorded, otherwise Not recorded; the cycles the owner removed are held back. |
| `insemination_treatments` | 120 | 0 | 120 | 0 | 0 | ai_treatments.csv, the protocol steps of the cycles imported. |
| `insemination_checks` | 19 | 0 | 19 | 0 | 0 | The pregnancy result of a cycle, where recorded (Open = not pregnant); no date is estimated. |
| `reported_figures` | 328 | 0 | 328 | 0 | 0 | client_pregnancy_reports.csv and reported_summaries.csv (migration 046, FR2.50): each line and figure as the client report or summary sheet wrote it, with its client and the transfer it describes; never counted. |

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

## Differences from rows already in the database

Existing values were kept. Columns that were empty in the database are filled only with `--fill-missing`.

| Table | Record | Column | Database | Dataset |
|---|---|---|---|---|
| transfer_provenance | ET-0001 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0002 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0003 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0004 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0005 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0006 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0007 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0008 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0009 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0010 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0011 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0012 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0013 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0014 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0015 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0016 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0017 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0018 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0019 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0020 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0021 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0022 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0023 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0024 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0025 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0026 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0027 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0028 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0029 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0030 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0031 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0032 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0033 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0034 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0035 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0036 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0037 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0038 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0039 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0040 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0041 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0042 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0043 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0044 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0045 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0046 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0047 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0048 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0049 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0050 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0051 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0052 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0053 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0054 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0055 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0056 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0057 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0058 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0059 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0060 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0061 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0062 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0063 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0064 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0065 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0066 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0067 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0068 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0069 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0070 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0071 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0072 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0073 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0074 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0075 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0076 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0077 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0078 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0079 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0080 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0081 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0082 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0083 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0084 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0085 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0086 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0087 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0088 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0089 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0090 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0091 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0092 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0093 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0094 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0095 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0096 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0097 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0098 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0099 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0100 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0101 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0102 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0103 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0104 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0105 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0106 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0107 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0108 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0109 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0110 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0111 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0112 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0113 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0114 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0115 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0116 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0117 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0118 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0119 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0120 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0121 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0122 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0123 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0124 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0125 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0126 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0127 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0128 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0129 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0130 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0131 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0132 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0133 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0134 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0135 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0136 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0137 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0138 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0139 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0140 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0141 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0142 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0143 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0144 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0145 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0146 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0147 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0148 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0149 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0150 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0151 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0152 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0153 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0154 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0155 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0156 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0157 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0158 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0159 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0160 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0161 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0162 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0163 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0164 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0165 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0166 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0167 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0168 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0169 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0170 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0171 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0172 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0173 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0174 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0175 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0176 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0177 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0178 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0179 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0180 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0181 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0182 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0183 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0184 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0185 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0186 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0187 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0188 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0189 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0190 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0191 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0192 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0193 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0194 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0195 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0196 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0197 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0198 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0199 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0200 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0201 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0202 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0215 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0204 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0205 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0206 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0207 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0208 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0226 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0210 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0211 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0212 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0213 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0214 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0229 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0216 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0217 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0218 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0219 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0220 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0221 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0222 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0223 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0224 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0225 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0231 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0227 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0228 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0237 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0230 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0239 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0232 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0233 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0234 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0203 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0236 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0209 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0238 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0235 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0240 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0241 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0242 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0243 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0244 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0245 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0246 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0247 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0248 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0249 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0250 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0251 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0252 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0253 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0254 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0255 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0256 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0257 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0258 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0259 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0260 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0261 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0262 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0263 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0264 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0265 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0266 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0267 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0268 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0269 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0270 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0271 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0272 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0273 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0274 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0275 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0276 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0277 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0278 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0279 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0280 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0281 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0282 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0283 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0284 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0285 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0286 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0287 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0288 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0289 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0290 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0291 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0292 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0293 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0294 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0295 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0296 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0297 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0298 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0299 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |
| transfer_provenance | ET-0300 | batch_id | 3a66aaeb-fdc0-51db-b691-1013e6f7c771 | 7253d9d8-2fb0-59ef-ac32-82c803a57522 |

… 643 more in the JSON report.

## Values the database stores rounded

None.

## Values kept only in case metadata

| Table it could not go to | Why | Records |
|---|---|---:|
| pregnancy_checks | Second check dated but no result recorded; no check row. | 39 |
| pregnancy_checks | First check dated but no result recorded; no check row. | 8 |

## Files not imported

- `animals.csv`: Index of donors and recipients; both are imported from their own files.
- `pregnancy_followups.csv`: Its checks, losses and calvings are imported from the transfer columns.
