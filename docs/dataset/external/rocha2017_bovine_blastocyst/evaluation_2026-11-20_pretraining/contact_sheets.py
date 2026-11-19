"""Contact sheets for looking at the two image sets side by side (20 November 2026; not part of the application).

    python contact_sheets.py <repository root>

Writes, into the git-ignored docs/dataset/external/kromp2023_human_blastocyst/data/contact/:
- human_by_icm.png: Kromp et al. 2023 human blastocysts (training split), 8 per inner-cell-mass grade A, B, C;
- bovine_by_grade.png: Rocha et al. 2017 bovine blastocysts, 8 per grade 1, 2, 3, from the 407 selection images only.
  The 72 locked images are neither shown nor read (dataset card: they are read once, for a chosen model).
"""
import random
import sys
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT))
from ml.grading.config import SEED  # noqa: E402
from ml.grading.real_labels import load_labeled_images, stratified_split  # noqa: E402

KROMP = ROOT / "docs/dataset/external/kromp2023_human_blastocyst/data/extracted"
ROCHA_IMAGES = ROOT / "docs/Blastocystimages/Blastocyst images"
OUT = ROOT / "docs/dataset/external/kromp2023_human_blastocyst/data/contact"
OUT.mkdir(parents=True, exist_ok=True)
TILE, PER_ROW = 220, 8
rng = random.Random(SEED)


def sheet(rows: list[tuple[str, list[Path]]], title: str, path: Path) -> None:
    head = 40
    canvas = Image.new("RGB", (160 + TILE * PER_ROW, head + TILE * len(rows)), "white")
    draw = ImageDraw.Draw(canvas)
    draw.text((10, 12), title, fill=(46, 54, 69))
    for r, (label, files) in enumerate(rows):
        y = head + r * TILE
        draw.text((10, y + TILE // 2 - 6), label, fill=(46, 54, 69))
        for c, file in enumerate(files[:PER_ROW]):
            img = Image.open(file).convert("RGB")
            img.thumbnail((TILE - 6, TILE - 6))
            canvas.paste(img, (160 + c * TILE + (TILE - img.width) // 2, y + (TILE - img.height) // 2))
    canvas.save(path)
    print("wrote", path.relative_to(ROOT), canvas.size)


human = pd.read_csv(KROMP / "Gardner_train_silver.csv", sep=";")
rows = []
for code, name in ((0, "ICM grade A"), (1, "ICM grade B"), (2, "ICM grade C")):
    picks = human[human["ICM_silver"] == code]["Image"].tolist()
    rows.append((f"{name} ({len(picks)})", [KROMP / "Images" / p for p in rng.sample(picks, min(PER_ROW, len(picks)))]))
sheet(rows, "Human day-5 blastocysts, Kromp et al. 2023 (CC BY 4.0): training split by inner cell mass grade", OUT / "human_by_icm.png")

data = load_labeled_images()
train_df, val_df, _locked = stratified_split(data, seed=SEED)
selection = pd.concat([train_df, val_df])
rows = []
for grade in (1, 2, 3):
    picks = selection[selection["grade_class"] == grade - 1]["figure_name"].astype(str).str.strip().tolist()
    rows.append((f"Grade {grade} ({len(picks)})", [ROCHA_IMAGES / f"{p}.jpg" for p in rng.sample(picks, min(PER_ROW, len(picks)))]))
sheet(rows, "Bovine blastocysts, Rocha et al. 2017: the 407 selection images by majority grade (locked 72 not shown)",
      OUT / "bovine_by_grade.png")
