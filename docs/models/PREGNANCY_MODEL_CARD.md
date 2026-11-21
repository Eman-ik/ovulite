# Model card: pregnancy estimate

| | |
|---|---|
| **Status** | Current. What the pregnancy model is, what it was trained on, and how well it does. |
| **Model version** | `v20261018_023917`, trained 18 October 2026 (seed 42) |
| **Source of these figures** | `ml/artifacts/v20261018_023917/metadata.json` and `MODEL_COMPARISON.md`. The model files are ignored by git, so a clean copy of the repository has neither the model nor these files (PLAN 6.1) |
| **Updated** | 21 November 2026 (inputs: no other model's output, AIG-10). Replace this card whenever a new version is approved to serve (FR5.23) |

## The short version

**The model does no better than chance.** On the holdout, its ROC-AUC is 0.49; 0.5 is a coin toss. It must not be
used to decide anything, and the prediction screen says the model is at chance (STATUS AIG-8). Training a better one is
PLAN step 6.2, and nothing is retrained without the owner's approval (DEC-40).

## What it is for

To estimate, before a transfer, how likely a pregnancy is at the first check, as decision support for the embryologist
and the veterinarian (SRS Module 5). It is never a diagnosis, and the person decides.

## Training data

| | Training | Holdout |
|---|---:|---:|
| Transfers | 311 | 165 |
| Pregnant at the first check | 64 (20.6%) | 72 (43.6%) |
| Donors | 34 | 30 |
| Dates | 1 May to 30 November 2025 | 1 to 17 December 2025 |

- **Source:** `docs/dataset/ovulite_cleaned_et_data.csv`, an older export of 523 transfers, of which these 476 have a
  result at the first check. The workbook now holds 931 transfers ([idea.md](../idea.md) §11), and training does not
  read the database (SRS OI-8).
- **Split:** by date, with the last weeks held out, and grouped by donor so a donor's embryos never sit on both sides.
- **Label:** Pregnant = 1 and Open = 0 at the first check; Recheck and missing results are left out.
- **Features:** 35, schema `pregnancy_features_v1.0`. Outcome columns are excluded.

**The holdout is unlike the training data.** Its pregnancy rate is more than twice the training rate, and it covers
only 17 days. Part of the poor result may come from that shift; the data cannot say how much.

## Results on the holdout

| Model | ROC-AUC | PR-AUC | Brier score | Note |
|---|---:|---:|---:|---|
| Logistic regression (chosen) | 0.488 | 0.510 | 0.279 | Before calibration |
| Logistic regression, calibrated | 0.489 | 0.461 | 0.271 | Calls every holdout case Open: 93 right, 72 pregnancies missed |
| XGBoost | 0.466 | 0.406 | 0.319 | Before calibration |
| TabPFN | — | — | — | Not installed; the calibrated logistic regression stood in |

A model that always says "Open" scores 56% accuracy on this holdout, because 56% of its cases are Open. That is why
accuracy is not reported as a measure of skill here.

## What the model leans on

The largest mean SHAP values are embryo stage (0.040), the CL on the right side (0.022), a Red Brahman donor (0.022) and
fresh or frozen (0.021). With a model at chance these are not findings about cattle, and the screen must not present
them as reasons.

## Known problems

| Problem | PLAN |
|---|---|
| At chance on the holdout | 6.2 |
| The interval shown with an estimate is fixed noise, not a real interval | 2.4 (FR5.8) |
| The estimate is not linked to the transfer, so it can never be checked against the outcome | 2.4 (FR5.5) |
| Explanations can name features the case does not have | 2.4 (FR5.9) |
| The model's risk bands use 35% and 65%; the SRS assumes 30% and 60% until calibration is known (OI-7) | 6.2 |
| Model files are not in git, so a deployment has no model | 6.1 |
| Trained on an old export, not on the database | 6.2 (OI-8) |

## Before a new version serves

It is trained from the database's records, checked with shuffled labels (it must fall to chance), reported with
ROC-AUC, PR-AUC, Brier score and calibration on a holdout like the data it will see, recorded in the model registry
(FR5.23), and approved by the owner. Its inputs are records, never another model's output (SRS AIG-10): the
training refuses any column where an estimate, a grader's answer or a quality-control score is kept
(`ml/model_inputs.py`); its `embryo_grade` is the embryologist's, which the grader never writes (DEC-112).
