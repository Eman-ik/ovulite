# Pregnancy model on every row: the programme's transfers and the demonstration's samples

Trained 2026-12-03 on 2,346 transfers with a first-check result: 929 of the programme's and 1,417 samples (ET 2001 and above, made for showing the screens, DEC-147). Served by the demonstration only (OVULITE_DEMO_MODEL); not the model in use elsewhere.

Every figure is measured on transfers the model being measured had not seen. The figures on **real** transfers are the ones that speak about real cows: samples are 55% pregnant and real transfers 29%, so a model that only tells a sample from a real record already scores well on all rows together.

| Measured on | Transfers | ROC-AUC (95% range) | Accuracy | Always the commoner answer | Balanced accuracy | Pregnant found (sensitivity) | Open found (specificity) | TN / FP / FN / TP |
|---|---|---|---|---|---|---|---|---|
| logistic: all rows (cross-validated) | 2,346 | 0.633 (0.61 to 0.66) | 59.0% | 55.3% | 0.593 | 62.1% | 56.6% | 734 / 563 / 398 / 651 |
| logistic: real transfers (cross-validated) | 929 | 0.528 (0.49 to 0.57) | 60.0% | 70.6% | 0.479 | 18.7% | 77.1% | 506 / 150 / 222 / 51 |
| logistic: samples (cross-validated) | 1,417 | 0.597 (0.57 to 0.63) | 58.4% | 54.8% | 0.564 | 77.3% | 35.6% | 228 / 413 / 176 / 600 |
| logistic: real, March 2026 on (trained on all before) | 441 | 0.459 (0.40 to 0.52) | 48.1% | 70.1% | 0.475 | 46.2% | 48.9% | 151 / 158 / 71 / 61 |
| xgboost: all rows (cross-validated) | 2,346 | 0.639 (0.62 to 0.66) | 60.2% | 55.3% | 0.603 | 60.4% | 60.1% | 779 / 518 / 415 / 634 |
| xgboost: real transfers (cross-validated) | 929 | 0.559 (0.52 to 0.60) | 64.0% | 70.6% | 0.537 | 28.6% | 78.8% | 517 / 139 / 195 / 78 |
| xgboost: samples (cross-validated) | 1,417 | 0.608 (0.58 to 0.64) | 57.7% | 54.8% | 0.563 | 71.6% | 40.9% | 262 / 379 / 220 / 556 |
| xgboost: real, March 2026 on (trained on all before) | 441 | 0.520 (0.46 to 0.58) | 54.4% | 70.1% | 0.503 | 40.2% | 60.5% | 187 / 122 / 79 / 53 |

**Saved:** xgboost, chosen by its cross-validated ROC-AUC on the real transfers. Threshold 0.5. The pipeline's own holdout figures were measured on the rows it trained on; metadata.json keeps them only as `*_in_sample`.
