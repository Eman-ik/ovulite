# OVULITE datasets

Structured CSV datasets built from the master workbook `docs/dataset/ET Summary.ods` (38 worksheets). The workbook was
only read; it is unchanged. No database was created or modified.

## Start here

| Document | What it answers |
|---|---|
| [DATA_DICTIONARY.md](DATA_DICTIONARY.md) | What every file and column means, how often it is filled, an example |
| [RELATIONSHIPS.md](RELATIONSHIPS.md) | How the files join: farm → animal → OPU → IVF → embryo → transfer → pregnancy |
| [DASHBOARD_METRICS.md](DASHBOARD_METRICS.md) | How to calculate each KPI, and what must not be counted |
| [DATA_VALIDATION_REPORT.md](DATA_VALIDATION_REPORT.md) | Record counts, duplicates, corrections, disagreements, what could not be structured |
| [WORKBOOK_COVERAGE.md](WORKBOOK_COVERAGE.md) | Where each of the 38 worksheets went |

## Files

| Area | Files |
|---|---|
| Farms and clients | `farms.csv`, `clients.csv` |
| Animals | `animals.csv` (all), `recipients.csv`, `donors.csv`, `sires.csv` |
| Laboratory | `opu_sessions.csv`, `opu_session_donors.csv`, `ivf_lab_batches.csv`, `embryos.csv` |
| Recipients | `recipient_treatment_cycles.csv`, `recipient_treatments.csv` |
| Embryo transfer | `embryo_transfers.csv`, `pregnancy_followups.csv` |
| Artificial insemination | `ai_records.csv`, `ai_treatments.csv` |
| Clients' orders and reports | `client_orders.csv`, `client_order_lines.csv`, `client_pregnancy_reports.csv` |
| Reported totals | `reported_summaries.csv` |

Two things to know before using them:

- **`pregnancy_status`: `No result` means no confirmed result.** The workbook's own word "Open" means *not pregnant* and is
  shown as `Not Pregnant`; the original is kept in the `*_result_recorded` columns.
- **Tags such as `2/4` or `04-08` look like dates to Excel.** Open the files with Data → From Text/CSV and set tag
  columns to Text to keep them as written.

## Rebuilding

```bash
python OVULITE_DATASETS/_audit/build_datasets.py     # workbook -> CSVs and audit files
python OVULITE_DATASETS/_audit/validate_datasets.py  # 78 checks
python OVULITE_DATASETS/_audit/write_docs.py         # DATA_DICTIONARY.md and WORKBOOK_COVERAGE.md
```

Python 3 standard library only. `_audit/` holds the scripts and the traceability files (see `_audit/README.md`); the
dashboard-facing CSVs carry no provenance columns.

## Loading into the database

`backend/scripts/import_ovulite_datasets.py` maps these CSVs onto the application's existing tables. With no
arguments it opens no database: it plans every row, validates it against the schema and writes
`_audit/import_dry_run_report.md`. Given `--database-url` it applies the plan in a transaction and rolls it back;
only `--commit` keeps the rows. A repeat import inserts nothing, and existing values are never overwritten. Records
the schema has no place for are held back and listed in the report, and the open questions above (possible duplicate
sires, ambiguous clients, PC1-pregnant/PC2-open transfers, client reports that differ) are imported as review flags,
not resolved.
