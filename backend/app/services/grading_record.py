"""Every grading result kept with its model version, its image, who asked and when (SRS FR6.9; Phase 2 step 28).

Before: the grading page's answer (POST /grade/embryo) was returned and kept nowhere unless an embryo was named; a kept
one pointed at its image only through a SHA-256, the image itself not stored; and the upload route never recorded its
image (it set no organization, the insert failed, and the failure was hidden behind an image_id of 0).

Now every answer of every grading route is an ``embryo_ai_assessments`` row with the model's name and version, the
SHA-256 of the bytes the model measured, the stored copy of the image (``image_id``: re-encoded without metadata, kept
under the uploads folder), the user and the time. The database refuses a new row without them (migration 043).
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.models.embryo_ai_assessment import EmbryoAIAssessment
from app.models.embryo_image import EmbryoImage
from app.models.user import User

_REPOSITORY = Path(__file__).resolve().parents[3]


def uploads_dir() -> Path:
    """``OVULITE_UPLOADS_DIR``, or ``uploads/`` at the repository's root. The demo sets it to its volume: inside the
    image the code is at /app/app, so a path counted from this file would land outside the volume."""
    return Path(os.getenv("OVULITE_UPLOADS_DIR") or _REPOSITORY / "uploads")


def keep_image(db: Session, user: User, stored_bytes: bytes, width: Optional[int], height: Optional[int],
               embryo_id: Optional[int] = None, notes: Optional[str] = None) -> EmbryoImage:
    """Store the image (once per content) and its record for this organization, and return the record."""
    digest = hashlib.sha256(stored_bytes).hexdigest()
    folder = uploads_dir() / "embryo_images"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest}.jpg"
    if not path.exists():
        path.write_bytes(stored_bytes)
    query = db.query(EmbryoImage).filter(EmbryoImage.organization_id == user.organization_id,
                                         EmbryoImage.file_hash == digest)
    query = query.filter(EmbryoImage.embryo_id.is_(None) if embryo_id is None else EmbryoImage.embryo_id == embryo_id)
    image = query.first()
    if image is None:
        image = EmbryoImage(organization_id=user.organization_id, embryo_id=embryo_id,
                            file_path=f"uploads/embryo_images/{digest}.jpg", file_hash=digest,
                            width_px=width, height_px=height, notes=notes)
        db.add(image)
        db.flush()
    return image


def record(db: Session, user: User, *, model_name: str, model_version: str, measured_bytes: bytes,
           image: EmbryoImage, embryo_id: Optional[int] = None, predicted_grade: Optional[int] = None,
           answer: Optional[str] = None, confidence: float, probabilities=None, features=None,
           image_metadata: Optional[dict] = None, image_quality: Optional[dict] = None) -> EmbryoAIAssessment:
    """FR6.9: one grading result, with its model version, its image, the user and the time (set by the database)."""
    assessment = EmbryoAIAssessment(
        organization_id=user.organization_id, embryo_id=embryo_id, model_name=model_name,
        model_version=model_version, predicted_grade=predicted_grade, answer=answer, confidence=confidence,
        probabilities=probabilities, features=features, image_metadata=image_metadata, image_quality=image_quality,
        image_sha256=hashlib.sha256(measured_bytes).hexdigest(), image_id=image.image_id,
        assessed_by_user_id=user.user_id)
    db.add(assessment)
    db.flush()
    return assessment
