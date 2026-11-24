"""An AI grading result, kept apart from the embryologist's own grade.

``embryos.grade`` is the human assessment and nothing here ever writes it. The
two are reported side by side and allowed to disagree — a disagreement is a
finding, not an error to be reconciled by overwriting one with the other.

Assessments accumulate rather than replace. The served grader changed from
EfficientNet-B0 to a morphometric model, so "what grade did the AI give" is
only answerable together with "which model, on which image, when".
"""

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, ForeignKey, Integer, JSON, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.mixins import OrganizationScopedMixin

if TYPE_CHECKING:
    from app.models.embryo import Embryo
    from app.models.embryo_image import EmbryoImage
    from app.models.user import User


class EmbryoAIAssessment(OrganizationScopedMixin, Base):
    __tablename__ = "embryo_ai_assessments"

    assessment_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    # Nullable: an image can be graded before it is attached to a record.
    embryo_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("embryos.embryo_id"), index=True
    )

    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version: Mapped[str] = mapped_column(String(100), nullable=False)

    # A grade 1 to 4, or, for the poor-or-usable grader (option A, migration 036, DEC-107 step 14), empty with
    # ``answer`` set instead: exactly one of the two.
    predicted_grade: Mapped[Optional[int]] = mapped_column(Integer)
    answer: Mapped[Optional[str]] = mapped_column(String(10))
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    probabilities: Mapped[Optional[dict]] = mapped_column(JSON)

    # The measured morphometrics, so an assessment is auditable without the
    # original image.
    features: Mapped[Optional[dict]] = mapped_column(JSON)
    # SRS FR6.9 (migration 043): the image as measured (SHA-256) and as stored (image_id), the user and the time;
    # a row without them is refused (ck_embryo_ai_provenance). app/services/grading_record.py writes them.
    image_sha256: Mapped[Optional[str]] = mapped_column(String(64))
    image_id: Mapped[Optional[int]] = mapped_column(ForeignKey("embryo_images.image_id"))

    # SRS FR6.6, FR6.15 (migration 054): what was entered with the image, and how it measured (sharpness, light, size).
    image_metadata: Mapped[Optional[dict]] = mapped_column(JSON)
    image_quality: Mapped[Optional[dict]] = mapped_column(JSON)

    assessed_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    assessed_at: Mapped[datetime] = mapped_column(server_default=func.now())
    notes: Mapped[Optional[str]] = mapped_column(Text)

    embryo: Mapped[Optional["Embryo"]] = relationship(back_populates="ai_assessments")
    assessed_by: Mapped[Optional["User"]] = relationship()
    image: Mapped[Optional["EmbryoImage"]] = relationship()

    @property
    def assessed_by_name(self) -> Optional[str]:
        return self.assessed_by.username if self.assessed_by is not None else None

    __table_args__ = (
        CheckConstraint("predicted_grade BETWEEN 1 AND 4", name="ck_embryo_ai_grade_range"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_embryo_ai_confidence"),
        CheckConstraint("answer IN ('poor', 'usable')", name="ck_embryo_ai_answer"),
        CheckConstraint("CASE WHEN answer IS NULL THEN predicted_grade IS NOT NULL ELSE predicted_grade IS NULL END",
                        name="ck_embryo_ai_grade_or_answer"),
        CheckConstraint("image_sha256 IS NOT NULL AND image_id IS NOT NULL AND assessed_by_user_id IS NOT NULL "
                        "AND assessed_at IS NOT NULL", name="ck_embryo_ai_provenance"),
    )
