# External dataset: Kromp et al. 2023 human blastocyst images

| | |
|---|---|
| **Status** | Current. What this image set is, how to get it, and what it was used for. |
| **Updated** | 1 December 2026 (the files deleted from this laptop) |
| **Used for** | Research only: the evaluation of 20 November 2026 ([evaluation_2026-11-20_pretraining](../rocha2017_bovine_blastocyst/evaluation_2026-11-20_pretraining/)), asked for by Inshal Zafar (DEC-117). Nothing built from it is in the application. |

## What this is

2,344 images of **human** day-5 blastocysts from 837 patients of one IVF clinic, each graded by the Gardner scheme:
expansion, inner cell mass (ICM) and trophectoderm (TE). For the 752 blastocysts transferred fresh, the clinical
outcome is recorded: biochemical pregnancy, ongoing pregnancy with a heartbeat, and live birth. Published with
"An annotated human blastocyst dataset to benchmark deep learning architectures for in vitro fertilization"
(Kromp et al., *Scientific Data* 10, 2023, doi:10.1038/s41597-023-02182-3).

- **Source:** Figshare, doi:10.6084/m9.figshare.20123153.v3, one file `Blastocyst_Dataset.zip`, 624,187,378 bytes,
  MD5 `d19532b4b6bc4792b44738b8930d9ad2` (checked on download, 20 November 2026).
- **Licence:** CC BY 4.0. Cite the paper and the Figshare record when it is used.

## Files (in `data/`, ignored by git)

**Deleted from this laptop on 1 December 2026** (owner): nothing in the application, the demo or the tests read them, and the
evaluation's result is kept in git. To repeat the evaluation, download the file again from the source above and check its MD5.

| File | What |
|---|---|
| `Images/` | 2,344 PNG images, 512 × 384, RGB (Hoffman modulation contrast; the embryo fills most of the frame) |
| `Gardner_train_silver.csv` | 2,044 images with one embryologist's grades ("silver"): expansion 0 to 4; ICM and TE 0 = A, 1 = B, 2 = C, 3 = not graded (before full expansion) |
| `Gardner_test_gold_onlyGardnerScores.csv` | 300 test images with the consensus of several embryologists ("gold"); ICM and TE "ND" when not graded |
| `Clincial_annotations.csv` (sic) | 754 transferred blastocysts: day, the grades, AMH, age, endometrial thickness, COC and MII counts, SS (positive hCG), HA (heartbeat), LB (live birth). 234 live births (31%) |
| `prediction_xception.csv`, `evaluate_prediction_results.py`, `Gardner_test_gold.xlsx` | The authors' example prediction and scoring script. Not run here |

Grades in the training split: ICM A 1,305, B 332, C 16, not graded 391; TE A 1,081, B 525, C 47, not graded 391.
The paper reports how far single experts agree with the consensus: expansion 0.78, ICM 0.74, TE 0.70 (accuracy).

To get it again:

```bash
curl -sL --fail -o docs/dataset/external/kromp2023_human_blastocyst/data/Blastocyst_Dataset.zip https://ndownloader.figshare.com/files/39348899
md5sum docs/dataset/external/kromp2023_human_blastocyst/data/Blastocyst_Dataset.zip   # d19532b4b6bc4792b44738b8930d9ad2
```

Unzip into `data/extracted/`. The archive holds no path outside its folder (checked).

## Limits to keep in mind

- **Human, not cattle.** Human and bovine blastocysts differ in size, colour and the look of the inner cell mass, and
  the images were taken differently: these fill the frame at high magnification, while the Rocha bovine images show a
  smaller embryo on a brown background (the two contact sheets in `data/contact/`).
- **Another grading scheme.** Gardner (expansion, ICM, TE) is not the quality grade 1 to 3 the programme records.
- **Clinical data of patients.** The records are anonymised by the publishers but hold patients' ages and hormone
  levels: the files stay in the git-ignored `data/` folder and are not copied into the application
  ([DATA_PROTECTION.md](../../../DATA_PROTECTION.md)).
- **Its outcomes are human pregnancies.** They cannot train or test the programme's pregnancy model, which is about
  cattle recipients.
