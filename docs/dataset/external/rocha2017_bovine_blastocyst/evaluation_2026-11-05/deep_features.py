"""Image features from pretrained networks (ImageNet weights, no retraining), averaged over four flips of each image."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torchvision.models as tvm
from PIL import Image

OUT = Path(sys.argv[1])
ROOT = Path(sys.argv[2])
torch.set_num_threads(6)
labels = pd.read_csv(ROOT / "docs/dataset/external/rocha2017_bovine_blastocyst/labels_clean.csv")
names = labels["figure_name"].astype(str).str.strip().tolist()
image_dir = ROOT / "docs/Blastocystimages/Blastocyst images"

MODELS = {
    "efficientnet_b0": (tvm.efficientnet_b0, tvm.EfficientNet_B0_Weights.IMAGENET1K_V1),
    "resnet50": (tvm.resnet50, tvm.ResNet50_Weights.IMAGENET1K_V2),
    "convnext_tiny": (tvm.convnext_tiny, tvm.ConvNeXt_Tiny_Weights.IMAGENET1K_V1),
}
only = sys.argv[3] if len(sys.argv) > 3 else None
EXPECTED = {"efficientnet_b0": 1280, "resnet50": 2048, "convnext_tiny": 768}
for key, (build, weights) in MODELS.items():
    if only and key != only:
        continue
    path = OUT / f"deep_{key}.npz"
    if path.exists():
        print(key, "already done", flush=True)
        continue
    net = build(weights=weights).eval()
    if key == "resnet50":
        net.fc = torch.nn.Identity()
    elif key == "efficientnet_b0":
        # Its forward pass has already pooled and flattened by the time it reaches the classifier.
        net.classifier = torch.nn.Identity()
    else:
        net.classifier = torch.nn.Sequential(net.classifier[0], net.classifier[1])
    prep = weights.transforms()
    with torch.no_grad():
        probe = net(torch.zeros(2, 3, 224, 224))
    if probe.shape != (2, EXPECTED[key]):
        raise SystemExit(f"{key}: expected 2 x {EXPECTED[key]} features, got {tuple(probe.shape)}")
    rows = []
    with torch.no_grad():
        for i, name in enumerate(names):
            img = Image.open(image_dir / f"{name}.jpg").convert("RGB")
            x = prep(img).unsqueeze(0)
            batch = torch.cat([x, x.flip(3), x.flip(2), x.flip(2).flip(3)])
            rows.append(net(batch).mean(0).numpy().ravel())
            if (i + 1) % 100 == 0:
                print(key, i + 1, flush=True)
    np.savez_compressed(path, names=np.array(names), X=np.stack(rows))
    print(key, "saved", np.stack(rows).shape, flush=True)
