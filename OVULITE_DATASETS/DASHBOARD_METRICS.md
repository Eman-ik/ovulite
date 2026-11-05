# Dashboard metrics

How each KPI is calculated from these files, and what it must not include. Figures in brackets are the values on the
build of 2026-10-28 (all dates, all farms); re-run `_audit/validate_datasets.py` to recompute them.

## Ground rules

1. **Count events from event files, never from reported totals.** `reported_summaries.csv` and the `*_reported` columns
   of `client_orders.csv` / `client_order_lines.csv` are figures someone wrote in a report. Show them as reported figures;
   never add them to counts of transfers or pregnancies.
2. **Artificial insemination is not embryo transfer.** `ai_records.csv` never enters an ET count or rate.
3. **A rate shows its numerator, denominator and period.** Show "N/A" when the denominator is 0; never 0 %.
4. **`No result` in these files means no confirmed result.** The workbook's own word "Open" means *not pregnant* and has been
   converted to `Not Pregnant`; the original is kept in `*_result_recorded`. `No result` cases are never counted as negatives.
5. **Client reports are views of transfers.** Never add `client_pregnancy_reports.csv` rows to transfer counts.

## Pregnancy status

| Recorded in the workbook | `pregnancy_status` | In the pregnancy rate |
|---|---|---|
| Pregnant | Pregnant | numerator and denominator |
| Open, Non Pregnant, Not Pregnant | Not Pregnant | denominator |
| blank, Recheck, anything unrecognised | No result | excluded |
| Abort…, Dead (…days) | (event) `pregnancy_loss = Yes` | PC1 stays as it was |
| Calved, Stillbirth | (event) `calving_outcome` | PC1 stays as it was |

## KPIs

| KPI | File | Calculation | Value |
|---|---|---|---|
| Registered animals | animals.csv | rows | 1,057 |
| Recipients / donors / sires | recipients / donors / sires | rows | 629 / 385 / 43 |
| Embryo transfers | embryo_transfers.csv | rows (each attempt counts) | 931 |
| Pregnant at PC1 | embryo_transfers.csv | `pregnancy_status = Pregnant` | 263 |
| Not pregnant at PC1 | embryo_transfers.csv | `pregnancy_status = Not Pregnant` | 656 |
| No confirmed result | embryo_transfers.csv | `pregnancy_status = No result` | 12 |
| **PC1 pregnancy rate** | embryo_transfers.csv | Pregnant ÷ (Pregnant + Not Pregnant) | 263 ÷ 919 = **28.6 %** |
| PC2 pregnancy rate | embryo_transfers.csv | `pc2_status` Pregnant ÷ (Pregnant + Not Pregnant), transfers with a PC2 only | 160 ÷ 210 = 76.2 % |
| Losses after a positive PC1 | embryo_transfers.csv | `pregnancy_loss = Yes` (13), plus `followup_conflict` set (46: pregnant at PC1, not pregnant at PC2). 44 of the 46 have no abortion written; 2 (ET-0278, ET-0366) have an undated abortion in the status column and are also among the 13 | 13 recorded + 44 between checks with no abortion written = 57 transfers; none of the 46 is confirmed by the vet team |
| Calvings recorded | embryo_transfers.csv | `calving_outcome` filled | 10 (8 calved, 2 stillbirths) |
| Fresh vs frozen | embryo_transfers.csv | PC1 rate grouped by `embryo_type` | Fresh 130 ÷ 463 = 28.1 %; Frozen 133 ÷ 456 = 29.2 % (12 with no result) |
| Monthly ET activity | embryo_transfers.csv | count by month of `et_date` | Oct 2025: 80 · Nov: 166 · Dec: 165 · Mar 2026: 225 · Apr: 205 |
| Farm performance | embryo_transfers.csv | PC1 rate grouped by `farm_id` | DZF 212 ÷ 763 = 27.8 %; Zayyan 12 ÷ 18; others under 20 results |
| Technician performance | embryo_transfers.csv | PC1 rate grouped by `et_technician`, with the denominator | Ruben 786 transfers; others ≤ 50 |
| Donor / sire comparison | embryo_transfers.csv | PC1 rate grouped by `donor_id` / `sire_id`, with the denominator | per group |
| Embryo grade distribution | embryo_transfers.csv | count by `embryo_grade`, `embryo_stage` | grade 1 in 930 of 931 |
| OPU activity | opu_sessions.csv | rows by `opu_date`; `record_basis` separates lab-report sessions (163) from sessions known only from transfers (111) | 274 |
| Oocyte collection | ivf_lab_batches.csv | sum of `oocytes_retrieved` over batches that record it; say how many | 2,617 over 98 of 163 batches |
| Cleavage rate | ivf_lab_batches.csv | Σ`cleaved` ÷ Σ`oocytes_in_culture` over batches recording both | 1,381 ÷ 1,945 = 71.0 % (74 batches) |
| Embryo yield | ivf_lab_batches.csv | Σ`a_grade_embryos` ÷ Σ`oocytes_retrieved`, batches recording both | 252 ÷ 2,133 = 11.8 % (74 batches) |
| Recipient preparation | recipient_treatment_cycles.csv | cycles with `transferred = Yes` ÷ cycles with `transferred` filled | 807 ÷ 857 |
| Pending pregnancy checks | embryo_transfers.csv | `pregnancy_status = No result`, by days since `et_date` | 12 |
| AI pregnancy rate | ai_records.csv | Pregnant ÷ (Pregnant + Not Pregnant), AI only | 14 ÷ 19 among the 41 inseminations, with 22 having no result; one more result (AI-001) has no insemination written. Too few to quote a rate |
| Client order progress | client_orders.csv | `pregnancies_required`, `first_pd_reported`, `second_pd_reported`, `remaining_reported` — **reported** | — |

## Cautions

- **Small groups.** Most farms, technicians, donors and sires have fewer than 20 transfers with a result. Show the
  denominator and a 95 % interval, and do not rank by rate or by raw pregnancy count.
- **The workbook's own totals differ from the records.** Its "Breakdown of IVF Pregnancies" says First PD 242, 2nd PD
  189, Abortions 53; the transfer register gives 263 pregnant at PC1 and 160 pregnant at PC2. The report's cut-off date
  and population are not stated, so the figures are kept side by side and not reconciled.
- **Lab rates.** Day-6/7/8 counts differ between the Matrix Dairy sheet and Sheet34 for 16 sessions; Sheet34's values
  are used (`_audit/recording_conflicts.csv`). Two cleavage rates above 100 % were left blank.
- **Client reports differ from the register on 47 lines** (PC2 results, abortions recorded only in the report, donor
  codes). Dashboards built on transfers use the register; the report version is in `client_pregnancy_reports.csv`.
