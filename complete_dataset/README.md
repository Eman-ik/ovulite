# The complete dataset

Every record as CSV files, joined by tag, code and ET number: 25 files, 30,088 rows.

| | |
|---|---|
| Embryo transfers | 2,515, May 2025 to December 2026 |
| Pregnant at the first check | 44.8% (1,049 of 2,344 with a result) |
| Still pregnant at the second check | 87.0% (718 of 825 checked again) |

| File | Rows | What it holds |
|---|---:|---|
| `01_farms.csv` | 11 | Farms |
| `02_clients.csv` | 38 | Clients |
| `03_staff.csv` | 7 | Staff and their roles |
| `04_donors.csv` | 387 | Donor cows |
| `05_sires.csv` | 43 | Sires |
| `06_recipients.csv` | 1,819 | Recipient cows |
| `07_protocols.csv` | 19 | Synchronization protocols, step by step |
| `08_opu_sessions.csv` | 657 | Egg collections (OPU) |
| `09_ivm_batches.csv` | 383 | Maturation batches |
| `10_ivf_batches.csv` | 544 | Fertilization batches |
| `11_embryos.csv` | 2,984 | Embryos |
| `12_embryo_grading.csv` | 2,053 | Looks at the embryos: day, stage, grade |
| `13_frozen_bank.csv` | 239 | Embryos in the frozen bank |
| `14_thaws.csv` | 760 | Thaws |
| `15_synchronization.csv` | 2,467 | Recipients on a protocol |
| `16_treatments.csv` | 8,122 | Treatments given |
| `17_recipient_assessments.csv` | 2,981 | Recipient evaluations |
| `18_embryo_transfers.csv` | 2,515 | Embryo transfers with both pregnancy checks |
| `19_pregnancy_checks.csv` | 3,030 | Pregnancy checks |
| `20_calvings_and_losses.csv` | 132 | Calvings and losses |
| `21_inseminations.csv` | 78 | Inseminations |
| `22_client_orders.csv` | 36 | Client orders |
| `23_client_order_lines.csv` | 411 | The lines of each order |
| `24_pregnancy_estimates.csv` | 351 | Pregnancy estimates |
| `25_lab_quality_by_month.csv` | 21 | The laboratory's rates by month |

2,515 transfers: 931 from the programme's workbook (ET 1 to 931), 1,584 generated to test the system at scale (ET 2001
to 3584). The workbook's own data, with how it was cleaned, is in [OVULITE_DATASETS](../OVULITE_DATASETS/README.md).

Open the files in Excel with Data, From Text/CSV, and set tag columns to Text: a tag such as `2/4` looks like a date.
