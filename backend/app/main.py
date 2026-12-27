import logging
import os
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect
from app.models import user  # noqa: F401  (the account model, registered before the app)
from app.models.organization import Organization
from app.version import VERSION
from app.services.log_safety import loggable_path
from app.services import server_clock
from app.api.auth import router as auth_router
from app.api.auth import ensure_default_admin, ensure_default_organization
from app.api.analytics import router as analytics_router
from app.api.cases import router as cases_router
from app.api.dashboard import router as dashboard_router
from app.api.research import router as research_router
from app.api.vet import router as vet_router
from app.api.lab import router as lab_router
from app.api.audit import router as audit_router
from app.api.reports import router as reports_router
from app.api.clients import router as clients_router
from app.api.donors import router as donors_router
from app.api.embryos import router as embryos_router
from app.api.import_data import router as import_router
from app.api.grading import router as grading_router
from app.api.health import router as health_router
from app.api.literature import router as literature_router
from app.api.canonical_intake import router as canonical_intake_router
from app.api.case_timeline import router as case_timeline_router
from app.api.corrections import router as corrections_router
from app.api.storage_locations import router as storage_locations_router
from app.api.controlled_lists import router as controlled_lists_router
from app.api.reported_figures import router as reported_figures_router
from app.api.consultations import router as consultations_router
from app.api.result_entry import router as result_entry_router
from app.api.review_flags import router as review_flags_router
from app.api.inseminations import router as inseminations_router
from app.api.client_orders import router as client_orders_router
from app.api.notifications import router as notifications_router, seen_router as bell_marks_router
from app.api.possible_reasons import router as possible_reasons_router
from app.api.outsider import public_router, viewer_router
from app.api.ivf_batches import router as ivf_batches_router
from app.api.opu_sessions import router as opu_sessions_router
from app.api.organizations import router as organizations_router
from app.api.matching import router as matching_router
from app.api.predictions import router as predictions_router
from app.api.protocol_logs import router as protocol_logs_router
from app.api.protocols import router as protocols_router
from app.api.qc import router as qc_router
from app.api.recipients import router as recipients_router
from app.api.sires import router as sires_router
from app.api.admin import router as admin_router
from app.api.laboratories import router as laboratories_router
from app.api.technicians import router as technicians_router
from app.api.transfers import router as transfers_router
from app.auth.dependencies import ANALYTICS_ROLES, LAB_READ_ROLES, OPU_READ_ROLES, RECORD_ROLES, STAFF_ROLES, require_role
from app.middleware import (
    error_handling_middleware,
    rate_limit_middleware,
    register_exception_handlers,
)
from app.middleware.idempotency import idempotency_middleware
from app.logging_config import setup_logging

# Initialize structured JSON logging before anything else
setup_logging()

logger = logging.getLogger(__name__)


from app.database import Base, engine, SessionLocal
from app.services import configuration, system_status


def init_db():
    """Initialize database."""
    pass


def _create_schema_if_unmanaged() -> None:
    """Build the schema from the models only when Alembic is not managing it.

    ``create_all`` and Alembic must not both own the schema. create_all builds
    tables from the current models and skips migrations entirely, which has
    two consequences that are silent until they bite:

    * A table created this way exists but never runs its migration's data
      steps. ``pregnancy_checks`` would come up empty rather than carrying
      migration 013's backfill of 299 historical diagnoses.
    * Alembic then finds the table already present and fails with
      DuplicateTable, or is stamped past the revision to get moving — which
      is how this database ended up reporting revision 007 while the tables
      from 008-011 all existed.

    So: if an ``alembic_version`` table is present, Alembic owns the schema
    and this does nothing. A genuinely fresh database with no migration
    history still gets a usable schema, which keeps local setup working.
    """
    if inspect(engine).has_table("alembic_version"):
        logger.info("Alembic manages this database; skipping metadata.create_all")
        return
    logger.warning(
        "No alembic_version table found — creating schema from models. "
        "Run 'alembic upgrade head' instead to get migration data steps."
    )
    Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Lifespan context for the FastAPI app."""
    server_clock.check()  # DEC-186: production's today is the organization's, never UTC by accident
    init_db()
    _create_schema_if_unmanaged()
    system_status.refuse_unexpected_schema(engine)  # SRS REL-14
    logger.info("Ovulite API started")

    # Seed the default admin for local/dev databases when no users exist.
    db = SessionLocal()
    try:
        ensure_default_organization(db)
        seeded = ensure_default_admin(db)
        if seeded:
            logger.info("Seeded default admin user during startup")
        # OVULITE runs as one organization and nothing creates another; say so loudly if the database disagrees.
        organizations = db.query(Organization.slug).order_by(Organization.organization_id).all()
        if len(organizations) > 1:
            logger.warning("OVULITE runs as a single organization, but this database has %d: %s",
                           len(organizations), ", ".join(slug for (slug,) in organizations))
        # SRS MAINT-8: a change to any configurable value is recorded the first time the application runs with it.
        try:
            recorded = configuration.record_at_start(db)
            if recorded and recorded["changed"]:
                logger.warning("Configuration changed with release %s: %s", recorded["release"],
                               ", ".join(c["label"] for c in recorded["changed"]))
        except Exception:  # noqa: BLE001 - never stop the start over the record; say so instead
            db.rollback()
            logger.exception("The configuration record could not be kept (migration 041 not applied?)")
        # Every client has a code (owner, 9 December 2026): clients saved before the rule are given theirs.
        from app.services import client_codes
        try:
            given = client_codes.fill_missing(db)
            db.commit()
            if given:
                logger.info("Gave %d client(s) a code", given)
        except Exception:  # noqa: BLE001 - never stop the start over it; say so instead
            db.rollback()
            logger.exception("Client codes could not be filled in")
        # SRS FR5.23 (Phase 7g): the installed model versions are registered; the one in use the first time serves.
        from app.services import model_registry
        try:
            model_registry.sync(db)
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
            logger.exception("The model versions could not be registered (migration 054 not applied?)")
        model_registry.use_registry()
    finally:
        db.close()

    yield

    logger.info("Ovulite API shutdown")


app = FastAPI(title="Ovulite API", version=VERSION, lifespan=lifespan)

register_exception_handlers(app)

# Who may reach each router at all (SRS §2.3.1). A route's own role check still applies on top, so a router-level
# rule only ever narrows. Outsiders reach nothing here but sign-in, their own account and the health check (SEC-17,
# DEC-21); veterinarians do not reach lab work (DEC-82); research views are for administrators and researchers (DEC-24);
# a researcher reads analyses and no record (DEC-146).
# tests/regression/test_role_access.py holds the whole matrix and fails on any operation it does not list.
STAFF_ONLY = [Depends(require_role(*STAFF_ROLES))]
RECORDS_ONLY = [Depends(require_role(*RECORD_ROLES))]
LAB_ONLY = [Depends(require_role(*LAB_READ_ROLES))]
ANALYSTS_ONLY = [Depends(require_role(*ANALYTICS_ROLES))]

app.include_router(auth_router, prefix="/auth", tags=["auth"])
app.include_router(cases_router, prefix="/cases", tags=["cases"], dependencies=RECORDS_ONLY)
app.include_router(clients_router, prefix="/clients", tags=["clients"], dependencies=RECORDS_ONLY)
app.include_router(donors_router, prefix="/donors", tags=["donors"], dependencies=RECORDS_ONLY)
app.include_router(sires_router, prefix="/sires", tags=["sires"], dependencies=RECORDS_ONLY)
app.include_router(recipients_router, prefix="/recipients", tags=["recipients"], dependencies=RECORDS_ONLY)
app.include_router(embryos_router, prefix="/embryos", tags=["embryos"], dependencies=RECORDS_ONLY)
app.include_router(opu_sessions_router, prefix="/opu-sessions", tags=["opu_sessions"],
                   dependencies=[Depends(require_role(*OPU_READ_ROLES))])  # DEC-178: the vet records the OPU
app.include_router(ivf_batches_router, prefix="/ivf-batches", tags=["ivf_batches"], dependencies=LAB_ONLY)
app.include_router(transfers_router, prefix="/transfers", tags=["transfers"], dependencies=RECORDS_ONLY)
app.include_router(technicians_router, prefix="/technicians", tags=["technicians"], dependencies=RECORDS_ONLY)
app.include_router(laboratories_router, prefix="/laboratories", tags=["laboratories"], dependencies=RECORDS_ONLY)
app.include_router(admin_router, prefix="/admin", tags=["admin"], dependencies=STAFF_ONLY)
app.include_router(protocols_router, prefix="/protocols", tags=["protocols"], dependencies=RECORDS_ONLY)
app.include_router(protocol_logs_router, prefix="/protocol-logs", tags=["protocol_logs"], dependencies=RECORDS_ONLY)
app.include_router(import_router, prefix="/import", tags=["import"], dependencies=RECORDS_ONLY)
app.include_router(predictions_router, prefix="/predict", tags=["predictions"], dependencies=STAFF_ONLY)
app.include_router(matching_router, prefix="/matching", tags=["matching"], dependencies=RECORDS_ONLY)
app.include_router(grading_router, prefix="/grade", tags=["grading"], dependencies=STAFF_ONLY)
app.include_router(qc_router, prefix="/qc", tags=["qc"], dependencies=LAB_ONLY)
app.include_router(analytics_router, prefix="/analytics", tags=["analytics"], dependencies=STAFF_ONLY)
app.include_router(dashboard_router, prefix="/dashboard", tags=["dashboard"], dependencies=STAFF_ONLY)
app.include_router(research_router, prefix="/research", tags=["research"], dependencies=ANALYSTS_ONLY)
app.include_router(vet_router, prefix="/vet", tags=["vet"], dependencies=RECORDS_ONLY)
app.include_router(result_entry_router, prefix="/vet", tags=["vet"], dependencies=RECORDS_ONLY)
app.include_router(lab_router, prefix="/lab", tags=["lab"], dependencies=LAB_ONLY)
app.include_router(audit_router, prefix="/audit", tags=["audit"], dependencies=STAFF_ONLY)
app.include_router(reports_router, prefix="/reports", tags=["reports"], dependencies=STAFF_ONLY)
app.include_router(organizations_router)
app.include_router(health_router, tags=["health"])
# The literature: administrators and researchers only (owner, 9 December; DEC-170).
app.include_router(literature_router, prefix="/literature", tags=["literature"], dependencies=ANALYSTS_ONLY)
app.include_router(canonical_intake_router, prefix="/intake", tags=["intake"], dependencies=RECORDS_ONLY)
app.include_router(case_timeline_router, prefix="/case-timeline", tags=["cases"], dependencies=RECORDS_ONLY)
app.include_router(corrections_router, prefix="/corrections", tags=["cases"], dependencies=RECORDS_ONLY)
app.include_router(storage_locations_router, prefix="/storage-locations", tags=["lab"], dependencies=LAB_ONLY)
# SRS FR2.12 (migration 045): culture media and semen suppliers, read by staff, kept by the laboratory.
app.include_router(controlled_lists_router, prefix="/lists", tags=["lists"], dependencies=RECORDS_ONLY)
app.include_router(reported_figures_router, prefix="/reported-figures", tags=["reported figures"], dependencies=RECORDS_ONLY)
# Viewers send consultation requests; each route names its roles (FR1.25, migration 030).
app.include_router(consultations_router, prefix="/consultations", tags=["consultations"])
app.include_router(review_flags_router, prefix="/review-flags", tags=["review flags"])
app.include_router(inseminations_router, prefix="/inseminations", tags=["inseminations"], dependencies=RECORDS_ONLY)
# Client orders (FR2.53–FR2.58, DEC-107 step 6): staff read progress and pairings; administrators write and read terms.
app.include_router(client_orders_router, prefix="/orders", tags=["orders"], dependencies=RECORDS_ONLY)
# DEC-205: what stands out on a transfer that did not end in a pregnancy (veterinarians and administrators).
app.include_router(possible_reasons_router, prefix="/possible-reasons", tags=["transfers"], dependencies=RECORDS_ONLY)
# Pregnancy checks due, for the bell of those who do or oversee them (DEC-170): administrators, embryologists, vets.
app.include_router(notifications_router, prefix="/notifications", tags=["notifications"], dependencies=RECORDS_ONLY)
# What each person cleared from the bell (DEC-190): every staff role, the researcher's bell too.
app.include_router(bell_marks_router, prefix="/notifications", tags=["notifications"], dependencies=STAFF_ONLY)
# Outsiders (SEC-17): totals only, separate from every staff endpoint; the public one needs no sign-in.
app.include_router(public_router, prefix="/public", tags=["public"])
app.include_router(viewer_router, prefix="/viewer", tags=["viewer"])


_PLAIN_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")

# Middleware order (SEC-18, PLAN step 2.6). Each one added wraps the ones added before it, so from the outside in:
# CORS, request id and logging, the error catcher, the rate limiter, the double-submission guard. CORS used to sit inside
# the error catcher and the rate limiter, so their answers (a generic 500, a 429) reached the browser without CORS
# headers and the screen said "the server could not be reached". The request id is now set before anything can fail,
# and every answer carries it.


@app.middleware("http")
async def idempotency_http_middleware(request: Request, call_next):
    # SRS REL-9 (Phase 2 step 31): the same submission, sent twice, is saved once (app/middleware/idempotency.py).
    return await idempotency_middleware(request, call_next)


@app.middleware("http")
async def rate_limit_http_middleware(request: Request, call_next):
    return await rate_limit_middleware(request, call_next)


@app.middleware("http")
async def error_handler_http_middleware(request: Request, call_next):
    return await error_handling_middleware(request, call_next)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    """Give every request an id, send it back as X-Request-ID, and log method, path, status and duration.

    An id the caller sends (a proxy tracing a request through) is kept when it is plain: letters, digits, dots, dashes
    and underscores, 64 at most. Anything else is replaced, so a header cannot write arbitrary text into the log.
    """
    offered = request.headers.get("x-request-id", "")
    request_id = offered if _PLAIN_REQUEST_ID.fullmatch(offered) else str(uuid.uuid4())
    request.state.request_id = request_id

    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Request-ID"] = request_id

    logger.info(
        "%s %s → %s (%.2fms) [%s]",
        request.method,
        loggable_path(request.url.path),  # SEC-15: an invitation link's token stays out
        response.status_code,
        duration_ms,
        request_id,
    )
    return response


LOCAL_ORIGINS = [f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (5173, 5174, 5175, 5176)]


def allowed_origins() -> list[str]:
    """Where the frontend may be opened from: this machine, or the deployment's own address (OVULITE_CORS_ORIGINS, comma-separated; a
    production server that names it allows nothing else). DEC-153."""
    named = [o.strip().rstrip("/") for o in os.getenv("OVULITE_CORS_ORIGINS", "").split(",") if o.strip()]
    if named and os.getenv("ENVIRONMENT") == "production":
        return named
    return LOCAL_ORIGINS + named


app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # The screens may read these: the id to quote when reporting an error, how long a throttled sign-in waits, and an
    # export's file name (without it the browser saved every export as ovulite-<dataset>.csv, undated).
    expose_headers=["X-Request-ID", "Retry-After", "Content-Disposition", "Idempotent-Replayed"],
)
