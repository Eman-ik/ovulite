"""
FastAPI Routes for Ovulite Autonomous Agent (decision support, module 11)
Exposes all 4 phases through REST endpoints

Every route that reads clinical records reads only the signed-in user's organization's records. Several used to run
SQL over every organization's tables; see the watchdog module for the scoped reads they now share.
"""

from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import ADMIN_ROLES, get_current_user, require_role
from app.database import engine as app_engine
from app.database import get_db
from app.models import ETTransfer
from app.models.user import User

# None of these routes is in the SRS's authorized surface, so the whole router is gated to admins (admin and
# organization_admin, which are the same role) rather than left open to any caller. Admin is a role within one
# organization, not across organizations.
router = APIRouter(
    prefix="/api/autonomous-agent",
    tags=["autonomous_agent"],
    dependencies=[Depends(require_role(*ADMIN_ROLES))],
)

# One background watchdog per organization, so status reports the one that start started.
_watchdogs: dict = {}


def _organization(user: User) -> int:
    if user.organization_id is None:
        raise HTTPException(status_code=403, detail="An organization is required")
    return user.organization_id


# ============================================================================
# Phase 1: Semantic Knowledge Layer
# ============================================================================

@router.post("/query", status_code=410)
async def query_knowledge_base(payload: dict):
    """Retired. It ran the caller's SQL SELECT directly against the database.

    A free-form query can read any organization's rows (and the users table), and no keyword filter can confine
    it to one organization, so it is not offered. The scoped routes below cover the agent's own reads.
    """
    raise HTTPException(
        status_code=410,
        detail="Free-form SQL was removed: it could read every organization's records. "
               "Use /upcoming-et-records or /diagnostics/low-confidence, which read your organization only.",
    )


@router.get("/upcoming-et-records")
async def get_upcoming_et_records(
    days_ahead: int = Query(7, ge=0, le=90),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Your organization's ET records scheduled from today to `days_ahead` days ahead."""
    from app.autonomous_agent.phase3_watchdog.watchdog import upcoming_transfers

    org_id = _organization(current_user)
    today = date.today()
    records = [
        {"transfer_id": t.transfer_id, "et_number": t.et_number, "et_date": t.et_date,
         "recipient_id": t.recipient_id, "farm_location": t.farm_location, "created_at": t.created_at}
        for t in upcoming_transfers(db, org_id, today + timedelta(days=days_ahead), today=today)
    ]
    return {"count": len(records), "records": records, "days_ahead": days_ahead}


@router.get("/vector-search")
async def search_knowledge_base(
    query: str,
    k: int = 5,
    threshold: float = 0.7
):
    """
    Search the knowledge base using keyword matching.

    Example: "embryo quality assessment techniques"
    Note: Uses keyword-based search (pgvector not required). The store is in memory and starts empty; it holds no
    organization's records.
    """
    from app.autonomous_agent.phase1_semantic import VectorStoreManager

    try:
        vector_store = VectorStoreManager(database_url="")
        results = await vector_store.search(query, k=k, threshold=threshold)
        return {
            "query": query,
            "results_count": len(results),
            "search_mode": "keyword_matching",
            "note": "Keyword-based search mode (pgvector not required)",
            "results": [
                {
                    "content": r.content,
                    "similarity_score": r.similarity_score,
                    "source": r.source,
                    "metadata": r.metadata
                }
                for r in results
            ]
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# Phase 2: Observability & Diagnostics Layer
# ============================================================================

@router.post("/diagnose/prediction")
async def diagnose_prediction(
    transfer_id: int,
    model_name: str,
    prediction_score: float,
    input_features: Optional[dict] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Generate a diagnostic report for a model prediction.

    Uses SHAP values to explain which features drove the prediction. The transfer must belong to your organization,
    and the features must be supplied: explaining invented features would describe nothing real.
    """
    org_id = _organization(current_user)
    if not db.query(ETTransfer.transfer_id).filter_by(transfer_id=transfer_id, organization_id=org_id).first():
        raise HTTPException(status_code=404, detail="Transfer not found")
    if not input_features:
        raise HTTPException(status_code=422, detail="input_features is required; a diagnosis needs the real inputs")
    if "xgboost" not in model_name.lower():
        raise HTTPException(status_code=422, detail=f"Model type not supported: {model_name}")

    try:
        import numpy as np

        from app.autonomous_agent.phase2_diagnostics import SHAPDiagnosticsEngine
        diagnostics = SHAPDiagnosticsEngine()
        report = diagnostics.explain_xgboost_prediction(
            np.array([list(input_features.values())]),
            list(input_features.keys()),
            prediction_score
        )
        report.transfer_id = transfer_id
        return report

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/diagnostics/low-confidence")
async def get_low_confidence_diagnostics(
    threshold: float = 0.85,
    limit: int = Query(10, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Your organization's predictions from the last 24 hours with a lower confidence bound below `threshold`."""
    from app.autonomous_agent.phase3_watchdog.watchdog import low_confidence_predictions

    org_id = _organization(current_user)
    rows = low_confidence_predictions(db, org_id, threshold, since=datetime.now() - timedelta(hours=24))
    predictions = [
        {"prediction_id": p.prediction_id, "transfer_id": p.transfer_id, "et_number": et_number,
         "model_name": p.model_name, "probability": float(p.probability),
         "confidence_lower": float(p.confidence_lower), "shap_json": p.shap_json, "predicted_at": p.predicted_at}
        for p, et_number in rows
    ]
    return {"threshold": threshold, "count": len(predictions), "predictions": predictions[:limit]}


# ============================================================================
# Phase 3: Proactive Watchdog Layer
# ============================================================================

@router.get("/watchdog/status")
async def get_watchdog_status(current_user: User = Depends(get_current_user)):
    """Status of your organization's background watchdog."""
    from app.autonomous_agent.phase3_watchdog import ProactiveWatchdog

    org_id = _organization(current_user)
    watchdog = _watchdogs.get(org_id) or ProactiveWatchdog(org_id, bind=app_engine)
    return {
        "status": "running" if watchdog.scheduler.running else "stopped",
        "check_interval_minutes": watchdog.check_interval_minutes,
        "confidence_threshold": watchdog.confidence_threshold,
        "et_warning_hours": watchdog.et_warning_hours,
        "active_triggers": len([t for t in watchdog.triggers if t.active])
    }


@router.post("/watchdog/start")
async def start_watchdog(current_user: User = Depends(get_current_user)):
    """Start background monitoring of your organization's records."""
    from app.autonomous_agent.phase3_watchdog import ProactiveWatchdog

    org_id = _organization(current_user)
    watchdog = _watchdogs.get(org_id)
    if watchdog is not None and watchdog.scheduler.running:
        return {"status": "already_running", "message": "The watchdog is already monitoring your organization"}
    watchdog = ProactiveWatchdog(org_id, bind=app_engine)
    watchdog.start_monitoring()
    _watchdogs[org_id] = watchdog
    return {"status": "started", "message": "Proactive watchdog is now monitoring your organization's records"}


@router.post("/watchdog/run-check")
async def run_manual_watchdog_check(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run the watchdog's checks on your organization's records now, and return what they found."""
    from app.autonomous_agent.phase3_watchdog import ProactiveWatchdog

    watchdog = ProactiveWatchdog(_organization(current_user), bind=db.get_bind())
    notifications = await watchdog.run_health_check()
    return {
        "status": "check_completed",
        "message": "Health check executed",
        "count": len(notifications),
        "notifications": [n.model_dump(mode="json") for n in notifications],
    }


# ============================================================================
# Phase 4: Research Intelligence Layer
# ============================================================================

@router.post("/research/discover")
async def discover_research_insights(
    keywords: Optional[List[str]] = None,
    max_results: int = 20
):
    """
    Discover research papers from arXiv relevant to Ovulite.

    Analyzes papers for improvements to CNN and XGBoost models. Reads no organization's records.
    """
    try:
        from app.autonomous_agent.phase4_research import ResearchIntegrator
        integrator = ResearchIntegrator()

        insights = await integrator.discover_and_integrate(keywords)

        # Sort by relevance
        insights_sorted = sorted(insights, key=lambda x: x.relevance_score, reverse=True)

        return {
            "count": len(insights_sorted),
            "insights": [
                {
                    "title": i.title,
                    "insight": i.insight,
                    "relevance_score": i.relevance_score,
                    "implementation_tip": i.implementation_tip,
                    "related_components": i.related_components,
                    "paper_url": i.paper_url
                }
                for i in insights_sorted[:max_results]
            ]
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/research/methods-profile")
async def get_ovulite_methods_profile():
    """Get the profile of Ovulite's current AI methods for research matching."""
    try:
        from app.autonomous_agent.phase4_research import OvuliteMethodProfile

        profile = OvuliteMethodProfile()

        return {
            "methods": {
                method: {
                    "description": details["description"],
                    "keywords": details["keywords"],
                    "improvement_areas": details["improvement_areas"]
                }
                for method, details in profile.methods.items()
            }
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
