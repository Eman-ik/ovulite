"""CNN backbone + metadata fusion + grading head (ROADMAP tasks 3.3-3.8).

Architecture (from REQUIREMENTS §4.2):
- EfficientNet-B0 backbone (pretrained, frozen early layers)
- Metadata branch: numeric + categorical → embedding
- Fusion: CNN embedding ⊕ metadata embedding → MLP → output
- Output heads: Grade (3-class) + Viability probability

SimCLR self-supervised pretraining module for the 482 unlabeled images.
"""

import logging

logger = logging.getLogger(__name__)

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    HAS_TORCH = True
except ImportError:
    HAS_TORCH = False


# ═══════════════════════════════════════════════════════════
# SimCLR Pretraining (Task 3.3)
# ═══════════════════════════════════════════════════════════

class SimCLRProjectionHead(nn.Module):
    """Projection head for SimCLR contrastive learning."""

    def __init__(self, input_dim: int = 1280, hidden_dim: int = 512, output_dim: int = 128):
        super().__init__()
        self.fc1 = nn.Linear(input_dim, hidden_dim)
        self.bn1 = nn.BatchNorm1d(hidden_dim)
        self.fc2 = nn.Linear(hidden_dim, output_dim)

    def forward(self, x):
        x = F.relu(self.bn1(self.fc1(x)))
        x = self.fc2(x)
        return F.normalize(x, dim=1)


class SimCLRModel(nn.Module):
    """SimCLR model wrapping EfficientNet-B0 backbone + projection head."""

    def __init__(self, projection_dim: int = 128):
        super().__init__()
        if not HAS_TORCH:
            raise ImportError("PyTorch required")

        from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0

        # Load pretrained EfficientNet-B0
        self.backbone = efficientnet_b0(weights=EfficientNet_B0_Weights.DEFAULT)
        feature_dim = self.backbone.classifier[1].in_features

        # Remove classifier head
        self.backbone.classifier = nn.Identity()

        # SimCLR projection head
        self.projection = SimCLRProjectionHead(
            input_dim=feature_dim,
            output_dim=projection_dim,
        )

    def forward(self, x):
        features = self.backbone(x)
        projections = self.projection(features)
        return features, projections


def nt_xent_loss(z1, z2, temperature: float = 0.5):
    """Normalized temperature-scaled cross-entropy loss for SimCLR."""
    batch_size = z1.shape[0]
    z = torch.cat([z1, z2], dim=0)  # (2B, D)
    sim = torch.mm(z, z.t()) / temperature  # (2B, 2B)

    # Mask out self-similarities
    mask = torch.eye(2 * batch_size, device=z.device).bool()
    sim = sim.masked_fill(mask, -1e9)

    # Positive pairs: (i, i+B) and (i+B, i)
    labels = torch.cat([
        torch.arange(batch_size, 2 * batch_size),
        torch.arange(batch_size),
    ]).to(z.device)

    return F.cross_entropy(sim, labels)


# ═══════════════════════════════════════════════════════════
# Metadata Branch (Task 3.5)
# ═══════════════════════════════════════════════════════════

class MetadataBranch(nn.Module):
    """Encodes embryo metadata into a fixed-size embedding.

    Handles: embryo_stage (numeric), embryo_grade (numeric),
    donor_breed (categorical), fresh_or_frozen (categorical),
    technician_name (categorical)
    """

    def __init__(
        self,
        n_numeric: int = 2,
        categorical_cardinalities: dict[str, int] | None = None,
        embedding_dim: int = 8,
        output_dim: int = 32,
    ):
        super().__init__()
        self.n_numeric = n_numeric

        # Categorical embeddings
        if categorical_cardinalities is None:
            categorical_cardinalities = {
                "donor_breed": 20,
                "fresh_or_frozen": 3,
                "technician_name": 10,
            }

        self.embeddings = nn.ModuleDict()
        total_cat_dim = 0
        for name, cardinality in categorical_cardinalities.items():
            emb_size = min(embedding_dim, (cardinality + 1) // 2)
            self.embeddings[name] = nn.Embedding(cardinality + 1, emb_size)  # +1 for unknown
            total_cat_dim += emb_size

        total_input = n_numeric + total_cat_dim
        self.mlp = nn.Sequential(
            nn.Linear(total_input, 64),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(64, output_dim),
            nn.ReLU(),
        )

    def forward(self, numeric_features, categorical_features: dict[str, torch.Tensor]):
        parts = [numeric_features]
        for name, emb_layer in self.embeddings.items():
            if name in categorical_features:
                parts.append(emb_layer(categorical_features[name]))

        x = torch.cat(parts, dim=1)
        return self.mlp(x)


# ═══════════════════════════════════════════════════════════
# Fusion Model (Tasks 3.4, 3.6, 3.8)
# ═══════════════════════════════════════════════════════════

class EmbryoGradingModel(nn.Module):
    """Fusion model: CNN backbone + metadata branch → MLP → grade + viability.

    Architecture REQUIREMENTS §4.2:
    - EfficientNet-B0 backbone (pretrained, frozen early layers)
    - Metadata branch embedding
    - Concatenation fusion
    - Grade head: 3-class classification (Grade 1/2/3)
    - Viability head: sigmoid probability
    """

    def __init__(
        self,
        backbone_feature_dim: int = 1280,
        metadata_output_dim: int = 32,
        n_grades: int = 3,
        categorical_cardinalities: dict[str, int] | None = None,
        freeze_backbone: bool = True,
    ):
        super().__init__()
        if not HAS_TORCH:
            raise ImportError("PyTorch required")

        from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0

        # ── CNN Backbone (Task 3.4) ──
        self.backbone = efficientnet_b0(weights=EfficientNet_B0_Weights.DEFAULT)
        actual_dim = self.backbone.classifier[1].in_features
        self.backbone.classifier = nn.Identity()

        if freeze_backbone:
            # Freeze everything except the last block (features[-1]) and classifier
            for name, param in self.backbone.named_parameters():
                if "features.8" not in name and "features.7" not in name:
                    param.requires_grad = False

        # ── Metadata Branch (Task 3.5) ──
        self.metadata_branch = MetadataBranch(
            n_numeric=2,
            categorical_cardinalities=categorical_cardinalities,
            output_dim=metadata_output_dim,
        )

        # ── Fusion MLP (Task 3.6) ──
        fusion_dim = actual_dim + metadata_output_dim
        self.fusion = nn.Sequential(
            nn.Linear(fusion_dim, 256),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.Dropout(0.2),
        )

        # ── Grade Head (Task 3.8) ── 3-class classification
        self.grade_head = nn.Linear(128, n_grades)

        # ── Viability Head (Task 3.8) ── binary probability
        self.viability_head = nn.Sequential(
            nn.Linear(128, 1),
            nn.Sigmoid(),
        )

        # Store backbone feature dim for Grad-CAM
        self._backbone_features = None
        self._gradient_hook = None

    def forward(self, image, numeric_meta, categorical_meta: dict):
        # CNN features
        cnn_features = self.backbone(image)

        # Metadata embedding
        meta_embedding = self.metadata_branch(numeric_meta, categorical_meta)

        # Fusion
        fused = torch.cat([cnn_features, meta_embedding], dim=1)
        fused = self.fusion(fused)

        # Output heads
        grade_logits = self.grade_head(fused)
        viability = self.viability_head(fused).squeeze(-1)

        return grade_logits, viability


# ═══════════════════════════════════════════════════════════
# Image-only grade classifier (real-label training, no metadata fusion)
# ═══════════════════════════════════════════════════════════

class EmbryoGradeClassifier(nn.Module):
    """CNN-only 3-class grade classifier for the verified real labels.

    No metadata branch and no viability head: there is no reliable
    per-image ET metadata or pregnancy-outcome linkage for the Rocha
    et al. 2017 image set (see ml/grading/real_labels.py), so this
    model is intentionally simpler than EmbryoGradingModel — it only
    predicts what the training labels actually support: image → grade.
    """

    def __init__(self, n_grades: int = 3, freeze_backbone: bool = True):
        super().__init__()
        if not HAS_TORCH:
            raise ImportError("PyTorch required")

        from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0

        self.backbone = efficientnet_b0(weights=EfficientNet_B0_Weights.DEFAULT)
        feature_dim = self.backbone.classifier[1].in_features
        self.backbone.classifier = nn.Identity()

        if freeze_backbone:
            # Freeze everything except the last two feature blocks, same
            # policy as EmbryoGradingModel / ROADMAP task 3.4.
            for name, param in self.backbone.named_parameters():
                if "features.8" not in name and "features.7" not in name:
                    param.requires_grad = False

        self.classifier_head = nn.Sequential(
            nn.Linear(feature_dim, 128),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(128, n_grades),
        )

    def forward(self, image):
        features = self.backbone(image)
        return self.classifier_head(features)


class EmbryoGradeOrdinalFusion(nn.Module):
    """Image + morphometrics, trained with a rank-consistent ordinal head.

    Two changes from :class:`EmbryoGradeClassifier`, each aimed at a specific
    measured weakness of that model:

    1. **Ordinal head (CORAL).** Emits ``n_grades - 1`` cumulative logits
       sharing one weight vector with independent biases, so predictions are
       rank-monotonic by construction. Cross-entropy gave the middle grade no
       reason to stay a band between its neighbours and its recall fell to
       0.192; an ordered loss penalises a 1-vs-3 error more than a 1-vs-2 one.

    2. **Metadata branch.** The 36 published morphometric variables (GLCM
       texture over the refractive ring and trophectoderm, grey-level
       statistics, ICM geometry) run through a small MLP and are concatenated
       with the image embedding before the head. Late fusion rather than early:
       the two branches describe the embryo at different levels, and with only
       482 images a late join is far less prone to overfitting than forcing the
       CNN to rediscover geometry it can simply be told.

    ``metadata`` is optional at inference so the same artifact still answers for
    an image whose morphometrics have not been computed; the branch contributes
    zeros in that case.
    """

    def __init__(
        self,
        n_grades: int = 3,
        n_metadata_features: int = 36,
        freeze_backbone: bool = True,
        metadata_dim: int = 32,
        head: str = "coral",
        use_metadata: bool = True,
        bias_init=None,
    ):
        super().__init__()
        if head not in ("coral", "softmax"):
            raise ValueError("head must be 'coral' or 'softmax'")
        self.head_type = head
        self.use_metadata = use_metadata
        if not HAS_TORCH:
            raise ImportError("PyTorch required")

        from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0

        self.n_grades = n_grades
        self.n_metadata_features = n_metadata_features

        self.backbone = efficientnet_b0(weights=EfficientNet_B0_Weights.DEFAULT)
        feature_dim = self.backbone.classifier[1].in_features
        self.backbone.classifier = nn.Identity()

        if freeze_backbone:
            # Same policy as the baseline so the comparison isolates the loss
            # and the fusion rather than the amount of trainable backbone.
            for name, param in self.backbone.named_parameters():
                if "features.8" not in name and "features.7" not in name:
                    param.requires_grad = False

        if use_metadata:
            self.metadata_branch = nn.Sequential(
                nn.Linear(n_metadata_features, 64),
                nn.BatchNorm1d(64),
                nn.ReLU(),
                nn.Dropout(0.2),
                nn.Linear(64, metadata_dim),
                nn.ReLU(),
            )
            fusion_in = feature_dim + metadata_dim
        else:
            self.metadata_branch = None
            fusion_in = feature_dim

        self.fusion = nn.Sequential(
            nn.Linear(fusion_in, 128),
            nn.ReLU(),
            nn.Dropout(0.3),
        )

        if head == "coral":
            # One shared weight vector, n_grades-1 independent biases. The
            # biases start at the training set's cumulative log-odds: left at
            # zero they never separated and the middle band closed entirely.
            self.coral_weights = nn.Linear(128, 1, bias=False)
            init = (
                torch.as_tensor(bias_init, dtype=torch.float32)
                if bias_init is not None
                else torch.zeros(n_grades - 1)
            )
            self.coral_bias = nn.Parameter(init.clone())
        else:
            self.softmax_head = nn.Linear(128, n_grades)

    def forward(self, image, metadata=None):
        image_features = self.backbone(image)
        if self.use_metadata:
            if metadata is None:
                metadata = torch.zeros(
                    image.size(0), self.n_metadata_features, device=image.device
                )
            image_features = torch.cat(
                [image_features, self.metadata_branch(metadata)], dim=1
            )
        fused = self.fusion(image_features)
        if self.head_type == "coral":
            # Broadcast the shared projection across the ordered thresholds.
            return self.coral_weights(fused) + self.coral_bias
        return self.softmax_head(fused)
