import logging
import os
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, require_role
from app.database import get_db
from app.models.user import User
from app.services import system_status
from app.version import VERSION

logger = logging.getLogger(__name__)
router = APIRouter()

START_TIME = time.time()


@router.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "ovulite-api",
        "version": VERSION,
        "timestamp": time.time(),
    }


@router.get("/health/db")
async def health_check_db(db: Session = Depends(get_db), _current_user: User = Depends(require_role(*ADMIN_ROLES))):
    try:
        db.execute(text("SELECT 1"))
        return {"database": "healthy"}
    except Exception:
        # The driver's message names the database host and user (SEC-18), so it stays in the log.
        logger.exception("Database health check failed")
        raise HTTPException(status_code=503, detail="The database is not reachable")


@router.get("/health/ml")
def health_check_ml(db: Session = Depends(get_db), _current_user: User = Depends(require_role(*ADMIN_ROLES))):
    # The model that is served (SRS FR5.23), not a file name: it looked for one no build writes and always said 503 (REL-12).
    part = next(p for p in system_status.status(db)["parts"] if p["name"] == "Pregnancy model")
    if part["state"] == "working":
        return {"ml_models": "healthy", "prediction_model": part["detail"]}
    raise HTTPException(status_code=503, detail=part["detail"])


@router.get("/health/readiness")
async def readiness_check(db: Session = Depends(get_db), _current_user: User = Depends(require_role(*ADMIN_ROLES))):
    try:
        db.execute(text("SELECT 1"))
        return {"ready": True}
    except Exception:
        raise HTTPException(status_code=503, detail="Service not ready")


@router.get("/metrics")
async def metrics(_current_user: User = Depends(require_role(*ADMIN_ROLES))):
    return {
        "uptime_seconds": int(time.time() - START_TIME),
        "env": os.getenv("ENVIRONMENT", "development"),
        "rate_limit_per_minute": int(os.getenv("RATE_LIMIT_PER_MINUTE", "120")),
    }
