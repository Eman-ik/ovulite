# Audit and traceability

Internal files. The dashboard-facing CSVs in the folder above carry no source columns; everything needed to trace a
value back to the workbook is here.

| File | Contents |
|---|---|
| `build_datasets.py` | Reads `docs/dataset/ET Summary.ods` (read-only, checksum verified before and after) and writes every CSV |
| `ods_read.py` | Dependency-free .ods reader. Reads typed values for dates and numbers, displayed text for identifiers |
| `validate_datasets.py` | The 80 validation checks; writes `validation_results.txt` |
| `write_review_lists.py` | Writes `docs/review/`: the vet team's questions and the inseminations with no result. An existing CSV may hold answers, so it is kept unless `--force` is given |
| `write_docs.py` | Generates DATA_DICTIONARY.md and WORKBOOK_COVERAGE.md; fails if a column is undocumented |
| `record_sources.csv` | Every output record → workbook sheet and row |
| `value_corrections.csv` | Every value changed or blanked: recorded value, output value, reason |
| `recording_conflicts.csv` | Every place two recordings disagree (both kept) |
| `sheet_coverage.csv` | Per worksheet: non-empty rows, rows used, how they were used |
| `unmapped_rows.csv` | Non-empty workbook rows not used by any dataset (empty) |
| `validation_results.txt` | Output of the last validation run |
| `import_dry_run_report.md` / `.json` | Offline dry run of `backend/scripts/import_ovulite_datasets.py`: rows per table, schema validation, held-back records, review flags. The JSON lists every record |
