# External dataset: Rocha et al. 2017 bovine blastocyst images

| | |
|---|---|
| **Status** | Current. What this image set is, how to get it, and what a grader built on it can honestly do. |
| **Updated** | 20 November 2026 |
| **State of the grader** | **Option A is installed (18 November 2026, DEC-107 step 14): the grader answers poor (grade 3) or usable (grades 1 and 2), not one of three grades. The owner answered on 25 November that grades 1 and 2 are both usable (DEC-156), and the vet team confirmed it on 2 December ([OI-19](../../../SRS.md#appendix-g-open-issues)).** |

## What this is

These 482 images (`blq1.jpg` to `blq482.jpg`) are the only embryo images Ovulite has. The programme has no images of
its own embryos yet. The set was published with expert grades, and a checksum comparison showed Ovulite's copy to be
byte-identical to the published files.

The programme's own `Embryo Grade` column cannot teach a model: 930 of its 931 embryos carry grade 1. This set has real
variation across three grades.

Git history holds no second embryo image set. The other archives there contain these same images, and the
`New_Records_*` files that were deleted on 1 November were synthetic and had no images.

## Source

- **Title:** Automatized image processing of bovine blastocysts produced in vitro for quantitative variable determination
- **Authors:** José Celso Rocha, Felipe José Passalia, Felipe Delestro Matos, Marcelo Fábio Gouveia Nogueira, Maria Beatriz Takahashi, Marc Peter Maserati Jr, Mayra Fernanda Alves, Tamie Guibu de Almeida, Bruna Lopes Cardoso, Andrea Cristina Basso
- **Journal:** Scientific Data (Nature), 2017
- **Article DOI:** [10.1038/sdata.2017.192](https://doi.org/10.1038/sdata.2017.192)
- **Dataset DOI (collection):** [10.6084/m9.figshare.c.3825241](https://doi.org/10.6084/m9.figshare.c.3825241)
- **Licence:** article text CC BY 4.0; dataset files CC0 (public domain). Attribution is given here as good academic practice.
- **Species:** *Bos indicus* blastocysts, per the Figshare item description.

## Files

| Location | Contents | In git |
|---|---|---|
| [`docs/dataset/Blastocystimages.zip`](../../Blastocystimages.zip) | The 482 images (27 MB) | Yes |
| `docs/Blastocystimages/Blastocyst images/` | The same images unpacked, where the code reads them. [RUNNING.md §9](../../../RUNNING.md#9-optional-grading-images-and-measurements) gives the command | No, ignored |
| `quantitative_variables_and_classification.xls` | The published file (Figshare article 5412988): 482 rows, 36 measured image variables, three graders' classifications and the modal grade | Yes |
| `labels_clean.csv` | The same data with a proper header and `figure_name` matching the image names | Yes |
| [`evaluation_2026-11-05/`](evaluation_2026-11-05/) | The scripts and results behind the evaluation below | Yes |
| `ml/artifacts/grading/extracted/` | This project's own 36 measurements of each image, made by `ml/grading/extract_all_features.py` | No, ignored |

## Labels and how far the experts agree

The label is the modal (majority) grade of three embryologists. Three images have no majority (blq35, blq46, blq53), so
479 are usable.

| Grade | Meaning | Images |
|---|---|---:|
| 1 | Excellent or good | 112 |
| 2 | Fair | 173 |
| 3 | Poor | 194 |

| Agreement | On all 482 | On the 479 with a majority |
|---|---:|---:|
| All three graders | 283 images, 58.7% | 59.1% |
| MFA and BLC | 82.0% (kappa 0.727) | 82.5% (kappa 0.735) |
| MFA and TGA | 73.7% (kappa 0.585) | 74.1% (kappa 0.592) |
| TGA and BLC | 61.2% (kappa 0.411) | 61.6% (kappa 0.416) |

## Limits to keep in mind

- **Another study's embryos.** No `blq` image links to a transfer in this programme, so the set says nothing about
  pregnancy outcomes.
- **Another kind of cattle.** The images are *Bos indicus*. Of the programme's 385 donors, 308 are Holstein Friesian, a
  *Bos taurus* breed (`OVULITE_DATASETS/donors.csv`). An earlier version of this card called the herd
  indicus-influenced, from an older export; the workbook does not support that.
- **Never tested here.** Every figure below is on this study's images. Nobody knows how a model would do on the
  programme's embryos, under its microscope, until the lab has graded images of its own.

## Evaluation of 5 November 2026

The owner asked whether grading can work from these images, with a target of **75 to 80% accuracy**.

**Result: the target is not met on three grades. The best model reached about 60 to 64%.** On the different question of
poor against usable it reached 77 to 83%. Nothing was installed.

**Method.** 72 images were locked away first. Choices were made by cross-validation (5 folds, 4 repeats) on the other
407, and the locked set was read once, for the chosen model only. These 72 are the same test split that earlier runs in
this repository used, so over the project's history they are not unseen; nothing in this selection read them before the
final test. With shuffled labels the method scored 38.8%, below the 40.5% of always guessing the commonest grade, so no
information is leaking.

### Locked test: 72 images, read once

| Measure | Result |
|---|---|
| Three grades | **46 of 72 = 63.9%**, 95% range 52.4 to 74.0% |
| Always guessing the commonest grade | About 40.5% |
| Macro F1 / kappa | 0.587 / 0.432 |
| Within one grade | 97.2% |
| Poor (3) against usable (1, 2), read from the same model | 60 of 72 = 83.3%, 95% range 73 to 90% |

### Choosing the model: the 407 selection images

Best result per set of inputs. The best of many comparisons is slightly flattered: a single 5-fold pass of the chosen
model on the same images gave 59.7%, not 62.6%. That is why the result above is given as about 60 to 64%.

| Inputs | Best model | Accuracy |
|---|---|---:|
| **This project's 36 measurements (chosen)** | SVM, C=1 | **62.6% ± 5.0** |
| Blend of three models, each the best on its inputs | | 61.0% ± 3.7 |
| The study's 36 published measurements (cannot be computed for a new photo) | Logistic regression | 57.7% ± 4.2 |
| Measurements plus pretrained deep features | Various | 52.2 to 56.7% |
| ConvNeXt deep features | Logistic regression | 54.9% ± 4.7 |
| EfficientNet deep features | SVM | 54.8% ± 4.7 |
| ResNet50 deep features | Random forest | 51.0% ± 5.7 |

### What would raise it

Also on the 407 selection images.

| What was tried | Result | Reading |
|---|---|---|
| More training images: 81, 162, 243, 325 | 54.0, 57.7, 60.6, 62.6% | About 4 to 5 points per doubling. A straight-line guess is 70% near 1,000 images and 80% near 5,000. This is a rough projection, not a promise: such curves usually flatten |
| Training only on images all three graders agree on | 58.3% on all images | Worse. On agreed images only it scores 67.7%, but those are the easy ones |
| A neural network like the study's | 58.5% (this project's measurements), 54.5% (the study's) | No gain |
| Answering only when most confident | 62.6% on 90% of images, 67.5% on 75%, 70.1% on 50% | Half the images get no answer, and it still falls short of 75% |
| Poor against usable, with a model trained for that question | 77.2% ± 3.9; always guessing "usable" scores 59.5% | Meets the target's range, on a simpler question |
| Good (1) against the rest | 79.1% ± 4.5; always guessing "not good" scores 76.7% | Barely better than guessing |

The published study reports 76.4% on a 15% holdout ([PMC5550425](https://pmc.ncbi.nlm.nih.gov/articles/PMC5550425)). It
was not reproduced here. Its test was also about 72 images, so it carries a similarly wide range.

### Options recorded; the owner chose A for the demo (17 November, DEC-107)

| Option | What changes | Cost |
|---|---|---|
| **A. Change the question** | The grader answers poor or usable, and the screen also states the three-grade figure | Needs the vet team to confirm that grades 1 and 2 are both usable |
| **B. More images** | The lab's own images, each graded by two or three embryologists under the same microscope settings | Long; about 5,000 images on the rough projection above |
| **C. Confident cases only** | The model declines hard images | Reaches about 70% on half the images, still short of the target |

SRS [OI-19](../../../SRS.md#appendix-g-open-issues) holds this as an open issue. Showing 80% by testing on training
images, choosing a lucky split or quietly dropping hard images would break the house style (DEC-41), and is not an option.

### Repeating it

The scripts are evidence, not part of the application. They need the images and measurements from RUNNING.md §9, and
`torch` and `torchvision` for the deep features. Running `search.py` reads the locked set again, so a second run is a
repeat of this test, not a new one.

```bash
EV=docs/dataset/external/rocha2017_bovine_blastocyst/evaluation_2026-11-05
OUT=/path/to/an/empty/scratch/folder
backend/venv/Scripts/python.exe $EV/deep_features.py "$OUT" .
backend/venv/Scripts/python.exe $EV/search.py "$OUT" .
backend/venv/Scripts/python.exe $EV/what_helps.py .
```

## Option A, 18 November 2026

`ml/grading/train_option_a.py` states its rules before its first run, and refuses a second one. It ran once, in the demo stack's Linux image: Windows Smart App Control blocked scikit-image's native file on this laptop at that moment (Code Integrity events 3077 and 3033), and the image has the same versions as the venv. Results in [`evaluation_2026-11-18_option_a/`](evaluation_2026-11-18_option_a/).

| Step | Result |
|---|---|
| Stored measurements against a fresh measurement of 20 images | The same |
| Four candidates on the 407, poor against usable (5 folds, 4 repeats) | Three-grade SVM read as poor against usable 77.6% ± 3.3; **SVM C=1 trained for the question 77.8% ± 3.8 (chosen)**; SVM C=3 76.2%; logistic regression 76.3% |
| Shuffled labels | 59.2%, the rate of always answering usable (59.5%): nothing leaks |
| Out of fold on the 407 | 77.9%; 58 answers below 0.60, 37 of them right |
| **Locked 72, read once for this model** | **61 right, 84.7% (95% range 74.7 to 91.2%)**; always usable 59.7%; poor found 23 of 29, usable 38 of 43; 15 answers below 0.60, 8 right; the other 57, 53 right |
| The installed model through the serving path (raw image bytes), on the same 72 | Identical, in the venv and in Docker: about 0.16 seconds an image |

The 72 were read once on 5 November, for the three-grade model, and once more here, for this model only, after it was chosen on the other 407: nothing was chosen from them. The installed model is the one tested, fitted on the 407; `ml/artifacts/grading/option_a_v1/` holds it with its metadata, and it is refused if its SHA-256 differs from the one recorded there. The grading screen shows these figures from that metadata. The 83.3% of 5 November read the three-grade model by its likeliest grade; this run reads every candidate by the probability of poor.

## Learning from other images, 20 November 2026

Asked by Inshal Zafar (DEC-117): would a network that has learned embryos elsewhere grade these better? Research
only; **nothing was installed, and the 72 locked images were not read** (only the 407 selection images, by the same
repeated cross-validation as on 5 and 18 November). Scripts, environment, log and figures:
[evaluation_2026-11-20_pretraining/](evaluation_2026-11-20_pretraining/) (`results.json`; the Docker image is defined
there because torch is blocked on the laptop).

First, an EfficientNet-B0 was trained for 6 passes on 2,044 **human** day-5 blastocysts
([Kromp et al. 2023](../kromp2023_human_blastocyst/DATASET_CARD.md), CC BY 4.0) to grade them by Gardner. On that
set's 300 gold-standard test images it reached expansion 75.2% (224 of 298), inner cell mass 66.4% (158 of 238) and
trophectoderm 59.4% (139 of 234); single human experts reach 78%, 74% and 70% against the same consensus. Then each
kind of features graded the bovine images:

| Features (best of logistic regression and SVM) | Three grades | Poor against usable |
|---|---:|---:|
| Always the commonest answer | 40.5% | 59.5% |
| **The 36 measurements the installed grader uses** | **62.1% ± 4.5** | **76.8% ± 4.1** |
| ImageNet EfficientNet-B0 (as on 5 November, 54.8%) | 54.0% ± 5.9 | 71.9% ± 5.2 |
| DINOv2 ViT-S/14, self-supervised (not tried before) | 60.3% ± 5.4 | 75.2% ± 4.2 |
| EfficientNet-B0 trained on the human blastocysts | 59.8% ± 4.1 | 75.0% ± 3.8 |
| That network's human Gardner grades, as 11 numbers | 47.3% ± 4.3 | 64.8% ± 4.7 |
| Measurements + DINOv2 | 61.9% ± 5.6 | 76.7% ± 5.1 |
| Measurements + the human-trained network | 60.1% ± 4.3 | 75.4% ± 3.6 |

**Reading.** Images learned elsewhere help an image model: DINOv2 and the human-trained network are 5 to 6 points
better than ImageNet features on three grades. But none beats the 36 measurements, and adding them to the
measurements changes nothing beyond the folds' spread (about ±4 to 6 points). The human grades themselves do not
carry over (47% against 40.5% by always guessing): human and bovine blastocysts look different, and the images were
taken differently (the contact sheets in the human set's `data/contact/`). The limit is still the number of graded
bovine images, as on 5 November: the installed grader stays as it is, and the way forward is the lab's own graded
images (Phase G).

## What a final grader needs (recommendation, 20 November 2026)

No model choice reaches the owner's target on this set: the 5 November evaluation tried measurements, three kinds of pretrained image features, blends and a network like the study's, and the limit was the 407 training images and their labels, not the method. A final grader for Ovulite is option B (PLAN §3, Phase G). In order:

1. **Images:** the lab's own blastocysts (mostly Holstein Friesian, *Bos taurus*), under its own microscope at one magnification and light, each linked to its embryo record and so, later, to its transfer.
2. **Labels:** the IETS stage and grade by two or three embryologists, each blind to the others; their agreement (kappa) is measured, because a model is judged against it. Degenerated embryos and stages other than blastocyst are included, so that "outside what the model can assess" (FR6.16) can be learned, not only declared.
3. **A locked test set** (about one image in five) chosen before any model is tried, and read once.
4. **The models to compare**, each by cross-validation on the rest:
   - the installed SVM on the 36 measurements, as the baseline, for poor against usable and for three grades;
   - gradient boosting (LightGBM or XGBoost) on the same measurements;
   - self-supervised image features (DINOv2, ViT-S/14), frozen, with logistic regression: tried on 20 November (above), 60.3% on three grades, better than ImageNet features (54%) but not than the measurements; worth trying again on the lab's own images, as is a network first trained on human blastocysts;
   - a fine-tuned network (EfficientNet-B0 or ConvNeXt-Tiny) trained end to end with rotations, flips and light changes: worth trying only from about 1,000 images (on the 482 it gave 54.2% on 4 September);
   - segmentation first (a U-Net, or SAM with a few corrected outlines) of the inner cell mass and the trophectoderm, whose measurements then feed the first two: the IETS grade is judged on those structures;
   - an ordinal loss (CORAL) for the image models, since grade 1 < 2 < 3 < 4, as `ml/grading/train_ordinal_fusion.py` began;
   - the best measurement model and the best image model stacked and calibrated (Platt or isotonic), with a low-confidence band that answers "for the embryologist" instead of a grade.
5. **The figure to beat:** the model's agreement with the embryologists' consensus, against their agreement with each other, on the locked set, with 95% intervals; once transfers are linked, whether its grade predicts pregnancy better than the embryologist's.

Time-lapse models (such as iDAScore) need time-lapse images, which the programme does not record. No model is trained or installed without the owner (DEC-112).

## What the code has today

- `ml/grading/` holds the feature extraction and training scripts, and Grad-CAM support in `models.py`. Since 18
  November `option_a.py` serves option A and `train_option_a.py` trains it.
- `backend/app/api/grading.py` holds `POST /grade/embryo`, `POST /grade/embryo-with-heatmap`, `GET /grade/model-info`,
  `POST /grade/upload`, `POST /grade/embryo/{embryo_id}` and `GET /grade/embryo/{embryo_id}/assessments`. With no model
  installed, the grading screen says so (FR6.19). Since 18 November `POST /grade/embryo` answers poor or usable, and an
  answer is kept on the embryo in `embryo_ai_assessments.answer` (migration 036). The heatmap needs the CNN, which is
  not installed.
- The screen is `frontend/src/features/ai/EmbryoGradingPage.tsx`. The similar-image search this card used to mention
  was removed on 5 November (FR6.13).
- Earlier runs are recorded only as figures: EfficientNet-B0 at 54.2% (macro F1 0.475) on 4 September 2026, and a
  measurement-based model at 58.7% ± 4.1 cross-validated. Their model files (`ml/artifacts/grading/real_labels_v1`,
  `simclr_backbone.pt`) are not on disk and `ml/artifacts/` is ignored by git, so they cannot be checked again.

### Wording fixed on 18 November

The code called 58.7% a "human-agreement ceiling". The figure is right, but the conclusion is not. It is how often all
three graders agree. The label needs only two of them, and pairs agree up to 82%, so 58.7% is not an upper limit on
accuracy against that label. The old model's accuracy happening to be the same number made the sentence look meaningful.

It appeared in `backend/app/api/grading.py`, `backend/app/schemas/grading.py`, `ml/grading/train_tabular_grading.py`,
`ml/grading/train_ordinal_fusion.py` and `ml/grading/run_ablation.py`; each now says what 58.7% is, and that it is not
an upper limit (DEC-107 step 14).
