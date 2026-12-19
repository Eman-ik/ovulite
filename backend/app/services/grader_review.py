"""The grader beside the embryologist (SRS FR6.17, FR6.18; Phase 7g, DEC-145).

* The same image file graded for two embryos is warned about: one of the two is probably mislabelled (FR6.17).
* An answer two grades away from the embryologist's grade flags the embryo for review (FR6.18). The served grader answers
  poor (grade 3) or usable (grade 1 or 2), not a grade: poor beside a recorded 1 is two grades; usable beside a recorded 3
  is one or two, so it is flagged too and says so. Poor beside a recorded 2 is one grade: a disagreement, not flagged. The
  flag is a question (`review_flags`), answered by the laboratory or the vet team and closed by an administrator; nothing
  changes the embryologist's grade.
* How often the two agree is counted by month, each embryo once per month and model (its latest answer), with an interval.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Optional

from sqlalchemy.orm import Session, joinedload

from app.models.embryo import Embryo
from app.models.embryo_ai_assessment import EmbryoAIAssessment
from app.models.embryo_image import EmbryoImage
from app.models.review_flag import CLOSED, OPEN, ReviewFlag
from app.services import embryo_codes

KIND = "grader_disagreement"
ANSWER_OF_GRADE = {1: "usable", 2: "usable", 3: "poor"}
WORDS = {"usable": "usable (grade 1 or 2)", "poor": "poor (grade 3)"}


def same_image_elsewhere(db: Session, organization_id: int, embryo_id: Optional[int], measured_sha256: Optional[str] = None,
                         stored_sha256: Optional[str] = None) -> list[str]:
    """Warnings when this very file is already kept for another embryo."""
    if embryo_id is None:
        return []
    others: dict[int, str] = {}
    if measured_sha256:
        for a in db.query(EmbryoAIAssessment).filter(EmbryoAIAssessment.organization_id == organization_id,
                                                     EmbryoAIAssessment.image_sha256 == measured_sha256,
                                                     EmbryoAIAssessment.embryo_id.isnot(None),
                                                     EmbryoAIAssessment.embryo_id != embryo_id):
            others.setdefault(a.embryo_id, f"graded for embryo {embryo_codes.name_of(db, a.embryo_id)}"
                              + (f" on {a.assessed_at:%Y-%m-%d}" if a.assessed_at else ""))
    if stored_sha256:
        for i in db.query(EmbryoImage).filter(EmbryoImage.organization_id == organization_id,
                                              EmbryoImage.file_hash == stored_sha256, EmbryoImage.embryo_id.isnot(None),
                                              EmbryoImage.embryo_id != embryo_id):
            others.setdefault(i.embryo_id, f"kept for embryo {embryo_codes.name_of(db, i.embryo_id)}")
    return [f"This same image file was already {text}: check which embryo it shows (SRS FR6.17)." for _, text in
            sorted(others.items())]


def grades_apart(answer: Optional[str], grade: Optional[int]) -> Optional[tuple[int, int]]:
    """How many grades lie between the answer and the embryologist's grade, as the least and the most; None when the two
    cannot be compared (no answer or no grade)."""
    spans = {"usable": (1, 2), "poor": (3, 3)}
    if answer not in spans or grade not in ANSWER_OF_GRADE:
        return None
    low, high = spans[answer]
    least = 0 if low <= grade <= high else min(abs(grade - low), abs(grade - high))
    return least, max(abs(grade - low), abs(grade - high)) if ANSWER_OF_GRADE[grade] != answer else least


def flag_if_far(db: Session, organization_id: int, embryo: Optional[Embryo], assessment: EmbryoAIAssessment,
                stated_grade: Optional[int] = None) -> Optional[ReviewFlag]:
    """FR6.18: the embryo flagged for review when the answer is, or may be, two grades from the embryologist's. One flag is
    open per embryo at a time."""
    if embryo is None:
        return None
    grade = embryo.grade if embryo.grade is not None else stated_grade
    apart = grades_apart(assessment.answer, grade)
    if apart is None or apart[1] < 2:
        return None
    still = db.query(ReviewFlag).filter(ReviewFlag.organization_id == organization_id, ReviewFlag.record_type == "embryo",
                                        ReviewFlag.record_key == str(embryo.embryo_id), ReviewFlag.kind == KIND,
                                        ReviewFlag.status != CLOSED).first()
    if still is not None:
        return still
    span = "2 grades" if apart[0] == apart[1] else f"{apart[0]} or {apart[1]} grades (the grader does not tell grades 1 and 2 apart)"
    flag = ReviewFlag(organization_id=organization_id, record_type="embryo", record_key=str(embryo.embryo_id), kind=KIND,
                      detail=f"Embryo {embryo_codes.label(embryo)}: the embryologist's grade is {grade}; the grader answered "
                             f"{WORDS[assessment.answer]}, probability {float(assessment.confidence):.0%} (assessment "
                             f"{assessment.assessment_id}, model {assessment.model_version}). They differ by {span}.",
                      source="grader", source_key=f"grader|{embryo.embryo_id}|{assessment.assessment_id}", status=OPEN)
    db.add(flag)
    db.flush()
    return flag


def agreement(db: Session, organization_id: int) -> dict:
    """How often the grader and the embryologist agree, by month and in all (FR6.18)."""
    from app.services.comparisons import wilson

    rows = (db.query(EmbryoAIAssessment).options(joinedload(EmbryoAIAssessment.embryo))
            .filter(EmbryoAIAssessment.organization_id == organization_id, EmbryoAIAssessment.embryo_id.isnot(None),
                    EmbryoAIAssessment.answer.isnot(None))
            .order_by(EmbryoAIAssessment.assessed_at).all())
    latest: dict = {}
    for a in rows:
        stated = (a.image_metadata or {}).get("manual_grade")
        grade = a.embryo.grade if a.embryo is not None and a.embryo.grade is not None else stated
        if grade not in ANSWER_OF_GRADE or a.assessed_at is None:
            continue
        latest[(a.assessed_at.strftime("%Y-%m"), a.model_version, a.embryo_id)] = ANSWER_OF_GRADE[grade] == a.answer
    months: dict = defaultdict(list)
    for (month, _, _), agreed in latest.items():
        months[month].append(agreed)

    def figures(values: list[bool]) -> dict:
        n, k = len(values), sum(values)
        low, high = wilson(k, n)
        return {"compared": n, "agreed": k, "rate": round(k / n, 4) if n else None,
                "low": None if low is None else round(low, 4), "high": None if high is None else round(high, 4)}
    return {"overall": figures([v for values in months.values() for v in values]),
            "months": [{"month": m, **figures(months[m])} for m in sorted(months)],
            "left_out": len(rows) - sum(len(v) for v in months.values()),
            "note": "Each embryo once per month and model (its latest answer), compared with the embryologist's grade as now "
                    "recorded: poor is grade 3, usable grade 1 or 2. An answer with no grade to compare, or a repeat, is "
                    "left out. Agreement is not accuracy: either may be wrong."}


def disagreements(db: Session, organization_id: int) -> list[dict]:
    flags = (db.query(ReviewFlag).filter(ReviewFlag.organization_id == organization_id, ReviewFlag.kind == KIND)
             .order_by(ReviewFlag.status != OPEN, ReviewFlag.flag_id.desc()).all())
    return [{"flag_id": f.flag_id, "embryo_id": int(f.record_key), "detail": f.detail, "status": f.status,
             "created_at": f.created_at, "answer": f.answer, "action_taken": f.action_taken} for f in flags]
