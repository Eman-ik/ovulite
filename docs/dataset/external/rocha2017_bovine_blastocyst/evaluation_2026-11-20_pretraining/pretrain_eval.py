"""Does learning from other embryo images help grade the bovine ones? (20 November 2026; research only, nothing installed)

Asked by Inshal Zafar on 20 November (option "Download + experiment", whose condition was the owner's approval for
training, DEC-112). Run in the research image (Dockerfile here), CPU only:

    docker run --rm -v <repo>:/work:ro -v <this folder>:/out ovulite-grading-research:2026-11-20 python /out/pretrain_eval.py

The bovine images are Rocha et al. 2017. Only the 407 selection images are read: the 72 locked images are neither
read, shown nor scored (the dataset card: they are read once, for a chosen model, and that was done on 18 November).
Every bovine figure below is repeated 5-fold cross-validation (4 repeats) on the 407, as on 5 and 18 November, so the
figures compare with the card's: three grades 62.6% (measurements, SVM), poor against usable 77.8% (SVM C=1).

Feature sets compared, each with logistic regression and an SVM (scaling, and PCA to 40 for wide sets, fitted inside
each fold):
- the 36 measurements the installed grader uses;
- ImageNet EfficientNet-B0 features (recomputed: the 5 November run gave 54.8%);
- DINOv2 ViT-S/14 features (self-supervised; not tried before);
- EfficientNet-B0 fine-tuned on 2,044 human day-5 blastocysts (Kromp et al. 2023, CC BY 4.0) to grade expansion,
  inner cell mass and trophectoderm, scored first on that set's 300 gold-standard test images;
- that network's own human grades (probabilities) as features;
- the measurements joined with each image set.
Choosing the best of several is slightly flattering; the card says so for the earlier runs too.
"""
import json
import os
import platform
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
import timm
import torch
import torch.nn as nn
import torchvision
import torchvision.models as tvm
import torchvision.transforms as T
from PIL import Image
from sklearn.base import clone
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

ROOT, OUT = Path("/work"), Path("/out")
FEAT = OUT / "features"
FEAT.mkdir(exist_ok=True)
os.environ.setdefault("TORCH_HOME", str(FEAT / "torch"))
os.environ.setdefault("HF_HOME", str(FEAT / "hf"))
sys.path.insert(0, str(ROOT))
from ml.grading.config import SEED  # noqa: E402
from ml.grading.real_labels import load_labeled_images, stratified_split  # noqa: E402

random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
torch.set_num_threads(os.cpu_count() or 4)
KROMP = ROOT / "docs/dataset/external/kromp2023_human_blastocyst/data/extracted"
ROCHA = ROOT / "docs/Blastocystimages/Blastocyst images"
started = time.time()


def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


# ── The bovine selection images (never the locked 72) ────────────────────────────────────────────────────────────────
data = load_labeled_images()
train_df, val_df, locked_df = stratified_split(data, seed=SEED)
selection = pd.concat([train_df, val_df]).reset_index(drop=True)
names = selection["figure_name"].astype(str).str.strip().tolist()
locked_names = set(locked_df["figure_name"].astype(str).str.strip())
assert len(names) == 407 and len(locked_names) == 72 and not set(names) & locked_names
y3 = selection["grade_class"].to_numpy()          # 0 = grade 1, 1 = grade 2, 2 = grade 3
ypu = (y3 == 2).astype(int)                         # poor (grade 3) against usable (grades 1 and 2)
morph = pd.read_csv(ROOT / "ml/artifacts/grading/extracted/extracted_features.csv").drop(columns=["grade_class"], errors="ignore")
morph["figure_name"] = morph["figure_name"].astype(str).str.strip()
X_morph = np.nan_to_num(morph.set_index("figure_name").loc[names].to_numpy(dtype=float))
assert X_morph.shape == (407, 36), X_morph.shape
rocha_files = [ROCHA / f"{n}.jpg" for n in names]
log(f"bovine: {len(names)} selection images read, {len(locked_names)} locked images not read")

NORM = T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
EVAL = T.Compose([T.Resize(256), T.CenterCrop(224), T.ToTensor(), NORM])


def image_features(key: str, net: nn.Module, files: list[Path]) -> np.ndarray:
    """Features averaged over four flips of each image, cached in features/ (git-ignored)."""
    path = FEAT / f"{key}.npz"
    if path.exists():
        return np.load(path)["X"]
    net.eval()
    rows = []
    with torch.no_grad():
        for i, file in enumerate(files):
            x = EVAL(Image.open(file).convert("RGB")).unsqueeze(0)
            batch = torch.cat([x, x.flip(3), x.flip(2), x.flip(2).flip(3)])
            out = net(batch)
            rows.append((out if isinstance(out, torch.Tensor) else torch.cat(out, 1)).mean(0).numpy().ravel())
            if (i + 1) % 100 == 0:
                log(key, i + 1)
    X = np.stack(rows)
    np.savez_compressed(path, X=X, names=np.array([f.name for f in files]))
    log(key, "features", X.shape)
    return X


# ── ImageNet EfficientNet-B0 and DINOv2, frozen ──────────────────────────────────────────────────────────────────────
imagenet = tvm.efficientnet_b0(weights=tvm.EfficientNet_B0_Weights.IMAGENET1K_V1)
imagenet.classifier = nn.Identity()
X_imagenet = image_features("bovine_imagenet_effnet_b0", imagenet, rocha_files)
dino = timm.create_model("vit_small_patch14_dinov2.lvd142m", pretrained=True, num_classes=0, img_size=224)
X_dino = image_features("bovine_dinov2_vits14", dino, rocha_files)

# ── EfficientNet-B0 fine-tuned on the human blastocysts ─────────────────────────────────────────────────────────────
ND = -100  # not defined (inner cell mass and trophectoderm are not graded before full expansion), left out of the loss
train_h = pd.read_csv(KROMP / "Gardner_train_silver.csv", sep=";")
test_h = pd.read_csv(KROMP / "Gardner_test_gold_onlyGardnerScores.csv", sep=";", encoding="utf-8-sig")


def codes(series, nd_values):
    out = []
    for v in series:
        s = str(v).strip()
        out.append(ND if s in nd_values or s in ("", "nan") else int(float(s)))
    return np.array(out)


human = {
    "train": (train_h["Image"].tolist(), codes(train_h["EXP_silver"], set()), codes(train_h["ICM_silver"], {"3"}),
              codes(train_h["TE_silver"], {"3"})),
    "test": (test_h["Image"].tolist(), codes(test_h["EXP_gold"], set()), codes(test_h["ICM_gold"], {"ND"}),
             codes(test_h["TE_gold"], {"ND"})),
}
TRAIN_T = T.Compose([T.RandomResizedCrop(224, scale=(0.6, 1.0)), T.RandomHorizontalFlip(), T.RandomVerticalFlip(),
                     T.RandomRotation(180), T.ColorJitter(0.3, 0.3, 0.2), T.ToTensor(), NORM])


class HumanSet(torch.utils.data.Dataset):
    def __init__(self, split, transform):
        self.files, self.exp, self.icm, self.te = human[split]
        self.transform = transform

    def __len__(self):
        return len(self.files)

    def __getitem__(self, i):
        img = Image.open(KROMP / "Images" / self.files[i]).convert("RGB")
        return self.transform(img), self.exp[i], self.icm[i], self.te[i]


class Gardner(nn.Module):
    def __init__(self):
        super().__init__()
        self.base = tvm.efficientnet_b0(weights=tvm.EfficientNet_B0_Weights.IMAGENET1K_V1)
        self.base.classifier = nn.Identity()
        self.drop = nn.Dropout(0.3)
        self.exp, self.icm, self.te = nn.Linear(1280, 5), nn.Linear(1280, 3), nn.Linear(1280, 3)

    def forward(self, x):
        f = self.drop(self.base(x))
        return self.exp(f), self.icm(f), self.te(f)


def human_test(model) -> dict:
    model.eval()
    loader = torch.utils.data.DataLoader(HumanSet("test", EVAL), batch_size=32, num_workers=2)
    hits = {"expansion": [0, 0], "inner cell mass": [0, 0], "trophectoderm": [0, 0]}
    with torch.no_grad():
        for x, e, i, t in loader:
            for (name, logits), truth in zip(zip(hits, model(x)), (e, i, t)):
                keep = truth != ND
                hits[name][0] += int((logits.argmax(1)[keep] == truth[keep]).sum())
                hits[name][1] += int(keep.sum())
    return {k: {"correct": c, "n": n, "accuracy": round(c / n, 4)} for k, (c, n) in hits.items()}


weights_path = FEAT / "human_gardner_effnet_b0.pt"
model = Gardner()
human_report = None
if weights_path.exists():
    model.load_state_dict(torch.load(weights_path))
    human_report = json.loads((FEAT / "human_test.json").read_text())
else:
    EPOCHS = 6
    loader = torch.utils.data.DataLoader(HumanSet("train", TRAIN_T), batch_size=32, shuffle=True, num_workers=2,
                                         generator=torch.Generator().manual_seed(SEED))
    optimiser = torch.optim.AdamW(model.parameters(), lr=3e-4, weight_decay=1e-4)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimiser, T_max=EPOCHS * len(loader))
    loss_fn = nn.CrossEntropyLoss(ignore_index=ND)
    per_epoch = []
    for epoch in range(EPOCHS):
        model.train()
        total = 0.0
        for x, e, i, t in loader:
            optimiser.zero_grad()
            pe, pi, pt = model(x)
            loss = loss_fn(pe, e) + loss_fn(pi, i) + loss_fn(pt, t)
            loss.backward()
            optimiser.step()
            schedule.step()
            total += float(loss) * len(x)
        report = human_test(model)
        per_epoch.append({"epoch": epoch + 1, "train_loss": round(total / len(loader.dataset), 4), "test": report})
        log(f"human epoch {epoch + 1}: loss {total / len(loader.dataset):.3f}; gold test "
            + ", ".join(f"{k} {v['accuracy']:.3f}" for k, v in report.items()))
    torch.save(model.state_dict(), weights_path)
    # The last epoch is reported, not the best: no epoch is chosen on the test images.
    human_report = {"epochs": per_epoch, "final": per_epoch[-1]["test"]}
    (FEAT / "human_test.json").write_text(json.dumps(human_report, indent=1))

X_human = image_features("bovine_human_gardner_effnet_b0", model.base, rocha_files)


class Heads(nn.Module):
    def __init__(self, m):
        super().__init__()
        self.m = m

    def forward(self, x):
        e, i, t = self.m(x)
        return torch.cat([e.softmax(1), i.softmax(1), t.softmax(1)], 1)


X_heads = image_features("bovine_human_gardner_heads", Heads(model), rocha_files)

# ── Grading the bovine selection images ──────────────────────────────────────────────────────────────────────────────
SETS = {
    "36 measurements (the installed approach)": X_morph,
    "ImageNet EfficientNet-B0": X_imagenet,
    "DINOv2 ViT-S/14": X_dino,
    "EfficientNet-B0 fine-tuned on human blastocysts": X_human,
    "its human Gardner grades (11 probabilities)": X_heads,
    "measurements + DINOv2": np.hstack([X_morph, X_dino]),
    "measurements + human-trained network": np.hstack([X_morph, X_human]),
}


def models(wide: bool) -> dict:
    reduce = [PCA(n_components=40, random_state=SEED)] if wide else []
    return {
        "logistic C=0.1": make_pipeline(StandardScaler(), *reduce, LogisticRegression(C=0.1, max_iter=4000, class_weight="balanced")),
        "logistic C=1": make_pipeline(StandardScaler(), *reduce, LogisticRegression(C=1, max_iter=4000, class_weight="balanced")),
        "svm C=1": make_pipeline(StandardScaler(), *reduce, SVC(C=1, gamma="scale", class_weight="balanced", random_state=SEED)),
    }


results = {}
for task, y in (("three grades", y3), ("poor against usable", ypu)):
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=4, random_state=SEED)
    folds = list(cv.split(X_morph, y))
    rows = []
    for fname, X in SETS.items():
        for mname, model_ in models(X.shape[1] > 100).items():
            scores = [float((clone(model_).fit(X[tr], y[tr]).predict(X[te]) == y[te]).mean()) for tr, te in folds]
            rows.append({"features": fname, "model": mname, "cv": round(float(np.mean(scores)), 4),
                         "std": round(float(np.std(scores)), 4)})
        best = max((r for r in rows if r["features"] == fname), key=lambda r: r["cv"])
        log(f"{task:20s} {fname:50s} best {best['model']:15s} {best['cv']:.3f} ± {best['std']:.3f}")
    results[task] = {"majority_rate": round(float(np.bincount(y).max() / len(y)), 4), "all": rows,
                     "best_per_features": {f: max((r for r in rows if r["features"] == f), key=lambda r: r["cv"]) for f in SETS}}

(OUT / "results.json").write_text(json.dumps({
    "run_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "minutes": round((time.time() - started) / 60, 1),
    "environment": {"python": platform.python_version(), "torch": torch.__version__, "torchvision": torchvision.__version__,
                    "timm": timm.__version__, "sklearn": sklearn.__version__, "threads": torch.get_num_threads()},
    "bovine": {"selection_images": 407, "locked_images_read": 0, "cv": "5-fold, 4 repeats, seed %d" % SEED},
    "human": {"source": "Kromp et al. 2023, Figshare 10.6084/m9.figshare.20123153.v3, CC BY 4.0",
              "train_images": len(human["train"][0]), "gold_test_images": len(human["test"][0]),
              "experts_vs_consensus_in_the_paper": {"expansion": 0.78, "inner cell mass": 0.74, "trophectoderm": 0.70},
              "this_network": human_report},
    "bovine_results": results,
}, indent=1))
log("done in", round((time.time() - started) / 60, 1), "minutes")
