"""Error answers (SRS SEC-18, PLAN step 2.6).

Every error answer is generic and carries the request's id (also in the X-Request-ID header), so a person can quote it
and the log line can be found. No answer contains exception text, SQL, stack traces, file paths or the values a
request sent: a 422 lists where each problem is and what is wrong, not the value that was refused.
"""
import logging

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette import status
from starlette.exceptions import HTTPException as StarletteHTTPException

from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.services.column_limits import CannotBeStored
from app.services.log_safety import loggable_path
from app.services.tenancy import CrossOrganizationReference
from app.services.versions import CHANGED_SINCE_READ, STALE_MESSAGE

logger = logging.getLogger(__name__)


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def public_errors(errors) -> list[dict]:
    """Validation errors without the values that were sent (`input`) or the validator's internals (`ctx`).

    FastAPI's 422 used to echo each refused value back, a password among them; the location and the message say
    enough to correct it.
    """
    return [{key: error[key] for key in ("type", "loc", "msg") if key in error} for error in jsonable_encoder(
        errors, custom_encoder={ValueError: str})]


async def error_handling_middleware(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception:  # pragma: no cover
        # The exception text stays in the log. It used to be the response's detail, which handed callers SQL
        # statements, bound values (a password hash among them) and server file paths.
        logger.exception("Unhandled error on %s %s [%s]", request.method, loggable_path(request.url.path),
                         _request_id(request))
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "Internal server error",
                "detail": "Something went wrong on the server. Quote the request id when reporting it.",
                "request_id": _request_id(request),
                "status_code": 500,
            },
        )


def register_exception_handlers(app):
    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        """The endpoint's own fixed message, with the request id beside it."""
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "request_id": _request_id(request)},
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={"detail": public_errors(exc.errors()), "request_id": _request_id(request)},
        )

    @app.exception_handler(CrossOrganizationReference)
    async def cross_organization_handler(request: Request, exc: CrossOrganizationReference):
        # A fixed sentence naming the field, never the value (app/services/tenancy.py).
        return JSONResponse(status_code=422, content={"detail": str(exc), "request_id": _request_id(request)})

    @app.exception_handler(CannotBeStored)
    async def cannot_be_stored_handler(request: Request, exc: CannotBeStored):
        # The field and its limit, never the value (app/services/column_limits.py).
        return JSONResponse(status_code=422, content={"detail": str(exc), "request_id": _request_id(request)})

    @app.exception_handler(IntegrityError)
    @app.exception_handler(DataError)
    async def database_refused_handler(request: Request, exc: IntegrityError | DataError):
        """A value the database itself refused, where no rule above did: the sender's to correct, not a server fault. The
        driver's text names constraints and values, so it stays in the log (SEC-18)."""
        logger.warning("The database refused a write on %s %s [%s]: %s", request.method, loggable_path(request.url.path),
                       _request_id(request), type(exc.orig).__name__)
        taken = getattr(exc.orig, "sqlstate", None) == "23505" or getattr(exc.orig, "pgcode", None) == "23505" or "UNIQUE" in str(exc.orig)
        return JSONResponse(status_code=409 if taken else 422, content={
            "detail": "This is already recorded: a value that must be unique is taken." if taken
            else "A value here is not one that can be stored. Check the fields and try again.",
            "request_id": _request_id(request)})

    @app.exception_handler(StaleDataError)
    async def stale_data_handler(request: Request, exc: StaleDataError):
        # Two saves read the same version and the other one won (SRS REL-8, app/services/versions.py).
        return JSONResponse(status_code=409, content={
            "detail": {"code": CHANGED_SINCE_READ, "message": STALE_MESSAGE}, "request_id": _request_id(request)})

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError):
        # An uncaught ValueError is a fault, not a message for the user: its text used to be the answer's detail
        # (SEC-18). Endpoints that mean to tell the user something raise HTTPException with a fixed message.
        logger.warning("Uncaught ValueError on %s %s [%s]: %s", request.method, loggable_path(request.url.path),
                       _request_id(request), exc)
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "error": "Request not processed",
                "detail": "This request could not be processed. If it keeps happening, report it with the request id.",
                "request_id": _request_id(request),
                "status_code": 400,
            },
        )
