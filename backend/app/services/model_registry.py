"""The model registry (SRS FR5.23, BR5.15; migration 054, DEC-145).

* Every installed version is registered: the pregnancy model's folders in ml/artifacts/v*, the embryo grader's in
  ml/artifacts/grading/option_a_v*. A new folder is a candidate: it is never served because it is the newest.
* The first time, the version in use is registered as serving, so nothing changes by itself.
* A candidate is approved when an administrator writes the review of its evaluation and the owner's approval; only an
  approved or retired version can be served (a retired one: the previous version restored), and its artifact must load
  and match its checksums first. The version it replaces is retired.
* A swap builds the new model whole, then replaces the served one in one step: a request already running keeps the model
  it began with (`ml.predict.get_predictor`).
* `OVULITE_PREDICTION_MODEL`, when the deployment sets it, pins the served version; the registry then says so and serves
  nothing else.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.model_version import APPROVED, CANDIDATE, GRADER, PREGNANCY, RETIRED, SERVING, ModelVersion
from app.models.user import User

logger = logging.getLogger(__name__)
FIRST = ("In use before the registry existed (migration 054): served since it was installed, with the evaluation recorded "
         "beside it.")
_CACHE_SECONDS = 15
_served: tuple[float, Optional[str]] | None = None


def _pregnancy_evaluation(metadata: dict) -> dict:
    from app.services.model_verdict import verdict

    judged = verdict(metadata)
    split = metadata.get("split") or {}
    return {"statement": judged["statement"], "experimental": judged["experimental"], "roc_auc": judged["roc_auc"],
            "tested_on": judged["holdout_n"], "best_model": metadata.get("best_model"),
            "trained_on": (split.get("train") or {}).get("n_samples"),
            "training_rate": (split.get("train") or {}).get("pregnancy_rate"),
            "training_period": (split.get("train") or {}).get("date_range")}


def _grader_evaluation(metadata: dict) -> dict:
    locked = metadata.get("locked") or {}
    return {"statement": f"Poor against usable, tested once on {locked.get('n')} images it had not seen: "
                         f"{locked.get('correct')} right; always answering usable {locked.get('always_usable', 0):.0%}.",
            "experimental": True, "tested_on": locked.get("n"), "correct": locked.get("correct"),
            "interval": locked.get("wilson_95"), "chosen": metadata.get("chosen"),
            "trained_on": (metadata.get("fitted_on"))}


def installed() -> list[dict]:
    """Every complete version on this server: kind, version, sha256, when trained, its recorded evaluation."""
    from ml.config import ARTIFACTS_DIR

    from ml.predict import PregnancyPredictor, model_file_of

    found = []
    folders = sorted(Path(ARTIFACTS_DIR).glob("v*")) if Path(ARTIFACTS_DIR).exists() else []
    for folder in folders:
        try:
            PregnancyPredictor._validate_artifact_dir(folder)
            metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
            sha = model_file_of(folder, metadata)[1]
        except (OSError, ValueError):
            continue
        found.append({"kind": PREGNANCY, "version": folder.name, "sha256": sha,
                      "trained_at": str(metadata.get("created_at") or "")[:40] or None,
                      "evaluation": _pregnancy_evaluation(metadata)})
    for folder in sorted((Path(ARTIFACTS_DIR) / "grading").glob("option_a_v*")):
        try:
            metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        found.append({"kind": GRADER, "version": folder.name, "sha256": metadata.get("model_sha256"),
                      "trained_at": str(metadata.get("trained_at") or "")[:40] or None,
                      "evaluation": _grader_evaluation(metadata)})
    return found


def _in_use(kind: str, versions: list[dict]) -> Optional[str]:
    """The version this server serves today, by the rule that was in force: the newest complete folder."""
    names = [v["version"] for v in versions if v["kind"] == kind]
    if kind == GRADER:
        from ml.grading.option_a import ARTIFACT_DIR
        return ARTIFACT_DIR.name if ARTIFACT_DIR.name in names else None
    if not names:
        return None
    from ml.predict import PregnancyPredictor
    try:
        return PregnancyPredictor._resolve_latest_valid_artifact_dir().name
    except FileNotFoundError:
        return None


def sync(db: Session) -> int:
    """Register what is installed and not registered yet. Returns how many were added. The caller commits."""
    versions = installed()
    known = {(m.kind, m.version) for m in db.query(ModelVersion.kind, ModelVersion.version)}
    serving = {k for (k,) in db.query(ModelVersion.kind).filter(ModelVersion.status == SERVING)}
    added = 0
    for kind in (PREGNANCY, GRADER):
        first = None if kind in serving or any(k == kind for k, _ in known) else _in_use(kind, versions)
        for v in versions:
            if v["kind"] != kind or (kind, v["version"]) in known:
                continue
            row = ModelVersion(**v, status=CANDIDATE)
            if v["version"] == first:
                row.status, row.review, row.serving_since = SERVING, FIRST, datetime.now(timezone.utc)
            db.add(row)
            added += 1
    db.flush()
    return added


def served_pregnancy_version() -> Optional[str]:
    """What the registry serves, for `ml.predict` (asked at most every 15 seconds); None when it cannot say."""
    global _served
    if _served is not None and time.monotonic() - _served[0] < _CACHE_SECONDS:
        return _served[1]
    from app.database import SessionLocal

    version = None
    db = SessionLocal()
    try:
        row = db.query(ModelVersion.version).filter(ModelVersion.kind == PREGNANCY, ModelVersion.status == SERVING).first()
        version = row[0] if row else None
    except Exception:  # noqa: BLE001 - no table yet, or no database: the older rule decides
        db.rollback()
        logger.debug("The model registry could not be read", exc_info=True)
    finally:
        db.close()
    _served = (time.monotonic(), version)
    return version


def forget_served() -> None:
    global _served
    _served = None


def use_registry() -> None:
    """Let the registry say which pregnancy model is served (called once, at the start of the app)."""
    from ml import predict

    predict.served_version_from(served_pregnancy_version)


def _owned(db: Session, model_version_id: int) -> ModelVersion:
    row = db.query(ModelVersion).filter(ModelVersion.model_version_id == model_version_id).first()
    if row is None:
        raise HTTPException(404, "Model version not found")
    return row


def _words(text: Optional[str], least: int, what: str) -> str:
    text = (text or "").strip()
    if len(text) < least:
        raise HTTPException(422, f"Write {what} ({least} characters or more).")
    return text


def approve(db: Session, user: User, model_version_id: int, review: str, owner_approval: str) -> ModelVersion:
    row = _owned(db, model_version_id)
    if row.status != CANDIDATE:
        raise HTTPException(409, f"This version is {row.status}; only a candidate is reviewed.")
    row.review = _words(review, 20, "the review of its evaluation")
    row.owner_approval = _words(owner_approval, 5, "who approved it and when (SRS BR5.15)")
    row.reviewed_by_user_id, row.reviewed_at, row.status = user.user_id, datetime.now(timezone.utc), APPROVED
    db.flush()
    return row


def pinned() -> Optional[str]:
    from ml.predict import MODEL_SETTING, pinned_version

    try:
        value = pinned_version()
    except FileNotFoundError:
        return f"{MODEL_SETTING} is set to a value that is not a version name"
    return f"{MODEL_SETTING} pins version {value} on this server" if value else None


def serve(db: Session, user: User, model_version_id: int, reason: str) -> ModelVersion:
    """Promote an approved version, or restore a retired one."""
    row = _owned(db, model_version_id)
    if row.status == SERVING:
        raise HTTPException(409, "This version is already serving.")
    if row.status == CANDIDATE:
        raise HTTPException(409, "This version has not been reviewed: it is approved first (SRS FR5.23).")
    if row.status == RETIRED and not row.review:
        raise HTTPException(409, "This version was retired before it was reviewed; it cannot be served.")
    why = _words(reason, 5, "why it is served now")
    if row.kind == GRADER:
        raise HTTPException(409, "One embryo grader is installed and its folder is fixed; another is served by a release "
                                 "with the owner's approval (OI-19).")
    if pinned():
        raise HTTPException(409, f"{pinned()}: change the deployment's setting instead.")
    from ml.predict import PregnancyPredictor

    try:
        loaded = PregnancyPredictor(version=row.version)  # whole, with its checksums, before anything changes
    except Exception:
        logger.exception("Model version %s cannot be loaded", row.version)
        raise HTTPException(409, "This version's files cannot be loaded or do not match their checksums on this server; "
                                 "nothing was changed.")
    if row.sha256 and loaded.model_sha256 != row.sha256:
        raise HTTPException(409, "This version's model file is not the one that was registered and reviewed; nothing was "
                                 "changed.")
    now = datetime.now(timezone.utc)
    current = db.query(ModelVersion).filter(ModelVersion.kind == row.kind, ModelVersion.status == SERVING).with_for_update().first()
    if current is not None:
        current.status, current.retired_at = RETIRED, now
        db.flush()  # one serving version at a time (partial unique index)
    row.status, row.serving_since, row.served_by_user_id, row.serve_reason, row.retired_at = (
        SERVING, now, user.user_id, why, None)
    db.flush()
    return row


def retire(db: Session, user: User, model_version_id: int, reason: str) -> ModelVersion:
    row = _owned(db, model_version_id)
    if row.status == SERVING:
        raise HTTPException(409, "Serve another version first: the serving one is retired when it is replaced.")
    if row.status == RETIRED:
        raise HTTPException(409, "This version is already retired.")
    row.serve_reason = _words(reason, 5, "why it is retired")
    row.status, row.retired_at = RETIRED, datetime.now(timezone.utc)
    db.flush()
    return row


def listed(db: Session) -> list[dict]:
    rows = db.query(ModelVersion).order_by(ModelVersion.kind, ModelVersion.model_version_id.desc()).all()
    ids = {i for r in rows for i in (r.reviewed_by_user_id, r.served_by_user_id) if i}
    names = {u.user_id: u.full_name or u.username for u in db.query(User).filter(User.user_id.in_(ids))} if ids else {}
    return [{**{k: getattr(r, k) for k in ("model_version_id", "kind", "version", "sha256", "status", "trained_at", "evaluation",
                                           "registered_at", "review", "owner_approval", "reviewed_at", "serving_since",
                                           "serve_reason", "retired_at")},
             "reviewed_by": names.get(r.reviewed_by_user_id), "served_by": names.get(r.served_by_user_id)} for r in rows]
