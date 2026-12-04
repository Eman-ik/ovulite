# Pregnancy Prediction — Model Comparison Report

**Generated:** 2026-10-18T02:39:29.780144
**Version:** v20261018_023917
**Seed:** 42

## Data Split

- **Training:** 311 samples (64 pregnant, 247 open, rate=20.6%), 34 donors, 2025-05-01 to 2025-11-30
- **Holdout:** 165 samples (72 pregnant, 93 open, rate=43.6%), 30 donors, 2025-12-01 to 2025-12-17

## Model Performance (Holdout Set)

| Model | ROC-AUC | PR-AUC | Brier | Accuracy | Precision | Recall | F1 |
|-------|---------|--------|-------|----------|-----------|--------|----|
| LogisticRegression | 0.4885 | 0.4613 | 0.2713 | 0.5636 | 0.0000 | 0.0000 | 0.0000 |
| XGBoost | 0.4852 | 0.4181 | 0.2889 | 0.5515 | 0.0000 | 0.0000 | 0.0000 |
| TabPFN (fallback: CalibratedLR) | 0.4885 | 0.4613 | 0.2713 | 0.5636 | 0.0000 | 0.0000 | 0.0000 |

**Best model:** logistic

## Top Feature Importance (SHAP)

| Rank | Feature | Mean |SHAP| |
|------|---------|---------------|
| 1 | embryo_stage | 0.0401 |
| 2 | cl_side__Right | 0.0224 |
| 3 | donor_breed__Red Brahman | 0.0217 |
| 4 | fresh_or_frozen__Fresh | 0.0209 |
| 5 | fresh_or_frozen__Frozen | 0.0205 |
| 6 | cl_measure_mm | 0.0199 |
| 7 | cl_side__Left | 0.0189 |
| 8 | donor_breed__Braford | 0.0179 |
| 9 | protocol_name__CIDR+GnRH+PGF+GnRH | 0.0163 |
| 10 | donor_breed__Grey Brahman | 0.0113 |
| 11 | sire_bw_epd | 0.0066 |
| 12 | donor_breed__Nukra | 0.0053 |
| 13 | donor_bw_epd | 0.0037 |
| 14 | bc_missing | 0.0001 |
| 15 | embryo_grade | 0.0000 |

## Calibration

Post-hoc isotonic calibration applied to all models.
Calibration curves are stored in metadata.json.

## Notes

- Feature count: 35
- Split strategy: temporal holdout (Dec 2025+) + GroupKFold by donor
- Leakage prevention: outcome columns excluded from features
- tabpfn: TabPFN not installed; used CalibratedLR as fallback
