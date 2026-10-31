import logging
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette import status

from app.services.tenancy import CrossOrganizationReference

logger = logging.getLogger(__name__)


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


async def error_handling_middleware(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception:  # pragma: no cover
        # The exception text stays in the log. It used to be the response's detail, which handed callers SQL
        # statements, bound values (a password hash among them) and server file paths.
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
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
    @app.exception_handler(CrossOrganizationReference)
    async def cross_organization_handler(request: Request, exc: CrossOrganizationReference):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "error": "Validation error",
                "detail": str(exc),
                "request_id": _request_id(request),
                "status_code": 400,
            },
        )
