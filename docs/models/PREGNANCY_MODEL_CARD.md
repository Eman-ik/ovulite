# Model card: pregnancy estimate

| | |
|---|---|
| **Status** | Current. What the pregnancy model is, what it was trained on, and how well it does. |
| **Model version** | `v20261018_023917`, trained 18 October 2026 (seed 42) |
| **Source of these figures** | `ml/artifacts/v20261018_023917/metadata.json` and `MODEL_COMPARISON.md`. The model files are ignored by git, so a clean copy of the repository has neither the model nor these files (PLAN 6.1) |
| **Updated** | 3 December 2026 (the demonstration's model again after its sample was rebuilt, DEC-163). 3 December 2026 (the demonstration's model on every row, DEC-162). 21 November 2026 (inputs: no other model's output, AIG-10). Replace this card whenever a new version is approved to serve (FR5.23) |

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

## Every kind of model, 25 November 2026 (nothing installed)

Asked for by the owner (DEC-148). 929 real transfers with a result (29.4% pregnant, the demo's records with the owner's corrections). 5 folds repeated 3
times, a cow in one half only, the cut-off chosen on the training half; the counts are the first repeat's. "Later" trains before March 2026 and
tests on March to May (441 transfers, 29.9% pregnant).

| Model | AUC, folds | TP | FN | TN | FP | AUC, later |
|---|---:|---:|---:|---:|---:|---:|
| Random forest | 0.600 ± 0.008 | 130 | 143 | 422 | 234 | 0.502 |
| Voting (LR + RF + XGB + CatBoost) | 0.599 ± 0.010 | 119 | 154 | 444 | 212 | 0.482 |
| Bagged trees | 0.597 ± 0.013 | 132 | 141 | 427 | 229 | 0.512 |
| XGBoost | 0.595 ± 0.013 | 145 | 128 | 401 | 255 | 0.506 |
| Gradient boosting | 0.589 ± 0.011 | 134 | 139 | 424 | 232 | 0.502 |
| Histogram boosting | 0.588 ± 0.013 | 150 | 123 | 363 | 293 | 0.516 |
| CatBoost | 0.587 ± 0.010 | 124 | 149 | 441 | 215 | 0.504 |
| Naive Bayes | 0.583 ± 0.005 | 176 | 97 | 327 | 329 | 0.468 |
| Extra trees | 0.580 ± 0.009 | 119 | 154 | 430 | 226 | 0.479 |
| Logistic Regression | 0.578 ± 0.010 | 181 | 92 | 326 | 330 | 0.454 |
| Linear discriminant (LDA) | 0.577 ± 0.011 | 173 | 100 | 321 | 335 | 0.459 |
| Quadratic discriminant (QDA) | 0.566 ± 0.003 | 121 | 152 | 415 | 241 | 0.468 |
| Neural network (MLP) | 0.556 ± 0.012 | 139 | 134 | 352 | 304 | 0.463 |
| Decision tree | 0.554 ± 0.008 | 204 | 69 | 209 | 447 | 0.483 |
| AdaBoost | 0.552 ± 0.012 | 204 | 69 | 211 | 445 | 0.514 |
| SVM (RBF) | 0.550 ± 0.004 | 137 | 136 | 393 | 263 | 0.443 |
| Gaussian process | 0.547 ± 0.005 | 138 | 135 | 357 | 299 | 0.468 |
| Nearest neighbours (k=25) | 0.509 ± 0.011 | 161 | 112 | 275 | 381 | 0.536 |
| Always the commonest answer | 0.497 ± 0.000 | 0 | 273 | 656 | 0 | 0.500 |
| Stacking (LR + RF + XGB, LR on top) | 0.400 ± 0.008 | 0 | 273 | 656 | 0 | 0.517 |

**Reading.** In the folds the best reach 0.60, because the folds mix months and the practices of a good month go with its results. On later months
every kind is at chance (0.44 to 0.54). No kind is better than the served one where it counts, so none is proposed. Adding generated records to the
training does not help; what would is better records: the embryo's grade (930 of the 931 are grade 1), progesterone, the recipient's
history and the second checks.

## A further attempt, 26 November 2026 (nothing installed)

Asked for by the owner: a better model from the real records now. The rules were fixed before any result was seen: only what is known before the
transfer (past rates count only results already known by then); the inputs and the model chosen on December 2025; one test on March to May 2026.

| | |
|---|---|
| Transfers with a result | 919 (263 pregnant) |
| Inputs | 63: the served ones, and for the first time the treatment sheet (freezing method, blastocyst kind, ovary, CL check, days from synchronization), culture medium, semen, the cow's own past, and past rates by farm, protocol, donor, sire, medium |
| Compared | 6 sets of inputs by 5 models (two logistic regressions, random forest, extra trees, boosting) = 30 |
| Chosen on December 2025 (165) | Boosting on the served inputs, the treatment sheet and the embryo: AUC 0.534 |
| **Test, March to May 2026 (431), once** | **AUC 0.499**; inside months 0.520; shuffled labels 0.442 to 0.565 |
| The best of the 30 on that test, seen afterwards | 0.537 (inside the shuffled range) |

Those months had been tested on before (the nineteen kinds above), so even 0.537 would be flattered. More inputs and other models do not help: what
decides a pregnancy is not in the records. Script: `docs/evidence/pregnancy-2026-11-26/attempt.py`.

## The demonstration's model on every row, 3 December 2026 (the demo only, DEC-162)

Asked for by the owner: one model trained on the programme's transfers and the demonstration's samples together. It is served by the demo
stack alone (`OVULITE_DEMO_MODEL`), not by this card's model. Every figure is on transfers the measured model had not seen:

| Measured on | Transfers | ROC-AUC (95% range) | Accuracy | Always the commoner answer | Pregnancies found |
|---|---|---|---|---|---|
| All rows together (cross-validated) | 2,474 | 0.76 (0.74 to 0.78) | 70.9% | 57.5% | 72% |
| **The programme's transfers** (cross-validated) | 929 | 0.54 (0.50 to 0.59) | 68.8% | 70.6% | 8% |
| The samples (cross-validated) | 1,545 | 0.67 (0.63 to 0.69) | 72.1% | 74.4% | 87% |
| **The programme's transfers from March 2026** (trained on all before) | 441 | 0.53 (0.47 to 0.58) | 68.3% | 70.1% | 5% |

Samples were 74% pregnant then (55% since DEC-163) and real transfers 29%, so a model that only tells a sample from a real record already scores well on all
rows together. On the programme's transfers it is not clearly better than chance: the cross-validated 95% range starts at 0.50, and on
the later months it reaches 0.47. Like this card's model, it says nothing reliable about a real cow: the samples add no knowledge of real cows.
Script: `scripts/train_all_data_model.py`; figures and the honest comparison: the folder's `metadata.json` (`all_data`) and `MODEL_COMPARISON.md`.

## The demonstration's model after the sample was rebuilt, 3 December 2026 (the demo only, DEC-163)

The same script and the same way, after the demonstration's samples were rebuilt like the programme's records at about 55%
pregnant (DEC-163). Folder `backups/demo/model/sample55-2026-12-03` (git-ignored), named by `DEMO_MODEL`; the model above is kept.
Boosting (XGBoost) was saved, chosen by its cross-validated ROC-AUC on the programme's transfers. Every figure is on transfers the
measured model had not seen:

| Measured on | Transfers | ROC-AUC (95% range) | Accuracy | Always the commoner answer | Pregnancies found |
|---|---|---|---|---|---|
| All rows together (cross-validated) | 2,346 | 0.64 (0.62 to 0.66) | 60.2% | 55.3% | 60% |
| **The programme's transfers** (cross-validated) | 929 | 0.56 (0.52 to 0.60) | 64.0% | 70.6% | 29% |
| The samples (cross-validated) | 1,417 | 0.61 (0.58 to 0.64) | 57.7% | 54.8% | 72% |
| **The programme's transfers from March 2026** (trained on all before) | 441 | 0.52 (0.46 to 0.58) | 54.4% | 70.1% | 40% |

Samples are 55% pregnant and real transfers 29%. On the programme's later months the range starts at 0.46, below a coin toss: it says
nothing reliable about a real cow, and the screens say so. Figures: the folder's `metadata.json` and `MODEL_COMPARISON.md`.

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
