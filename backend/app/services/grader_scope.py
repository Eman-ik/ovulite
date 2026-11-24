"""What the embryo grader can assess (SRS FR6.16; the Must gaps, step 18).

The grader was trained and tested on blastocyst images graded 1 to 3 by three embryologists (Rocha et al. 2017; the
dataset card). An embryo whose own record says it is not a blastocyst (IETS stages 1 to 4) or is degenerate (IETS grade
4) is outside what it can assess: for such an embryo the server answers "outside what the model can assess" and never
runs the model, so a dead embryo never comes back as "poor" (grade 3). IETS stages 5 to 9 are the blastocyst stages;
the published images do not record their stage, so all five are taken as within. An embryo with no stage or grade
recorded, or an image sent with no embryo, cannot be checked: the screen says what the grader was trained on before
any image is sent (FR6.10).
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException

from app.models.embryo_observation import ObservationStageLabel

BLASTOCYST_STAGES = range(5, 10)  # IETS 5 early blastocyst to 9 hatched blastocyst
DEGENERATE_GRADE = 4
OUTSIDE = "outside_model"


def _stage_label(stage: int) -> str:
    return ObservationStageLabel.LABELS.get(stage, "an unknown stage")


def outside_reason(embryo) -> Optional[str]:
    """Why this embryo is outside what the grader can assess, or None when its record does not say so."""
    if embryo.grade == DEGENERATE_GRADE:
        return f"embryo #{embryo.embryo_id} is recorded as grade 4 (degenerate)"
    if embryo.stage is not None and embryo.stage not in BLASTOCYST_STAGES:
        return (f"embryo #{embryo.embryo_id} is recorded at IETS stage {embryo.stage} ({_stage_label(embryo.stage)}), "
                "not a blastocyst stage (5 to 9)")
    return None


def refuse_if_stated_outside(stage: Optional[int], grade: Optional[int]) -> None:
    """The same for what is entered with the image (FR6.6), when no embryo record says it."""
    reason = None
    if grade == DEGENERATE_GRADE:
        reason = "it is entered as grade 4 (degenerate)"
    elif stage is not None and stage not in BLASTOCYST_STAGES:
        reason = f"it is entered at IETS stage {stage} ({_stage_label(stage)}), not a blastocyst stage (5 to 9)"
    if reason:
        _refuse(reason)


def refuse_if_outside(embryo) -> None:
    """422 ``outside_model`` for an embryo the grader cannot assess, before any image is measured."""
    reason = outside_reason(embryo)
    if reason:
        _refuse(reason)


def _refuse(reason: str) -> None:
    raise HTTPException(422, {
        "code": OUTSIDE,
        "message": f"Outside what the model can assess: {reason}. The grader was trained on blastocysts graded 1 to "
                   "3; it gives no answer for this embryo, and the embryologist's grade stands.",
    })
