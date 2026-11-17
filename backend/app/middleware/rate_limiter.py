import os
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse

from app.services.client_address import client_address


RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "120"))
_WINDOW_SECONDS = 60
_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


# The outsider pages too (SRS SEC-12): the public one needs no sign-in.
_PROTECTED_PREFIXES = ("/predict", "/grade", "/analytics", "/qc", "/public", "/viewer")
_EXEMPT_PREFIXES = ("/health", "/docs", "/openapi.json", "/redoc")


def _client_key(request: Request) -> str:
    # X-Forwarded-For only from a trusted proxy: it used to be taken from anyone, so a client could pick a new
    # address for each request and never reach the limit (security review P4).
    return client_address(request)


async def rate_limit_middleware(request: Request, call_next):
    path = request.url.path
    if path.startswith(_EXEMPT_PREFIXES) or not path.startswith(_PROTECTED_PREFIXES):
        return await call_next(request)

    key = f"{_client_key(request)}:{path.split('/')[1]}"
    now = time.time()
    bucket = _BUCKETS[key]

    while bucket and now - bucket[0] > _WINDOW_SECONDS:
        bucket.popleft()

    if len(bucket) >= RATE_LIMIT_PER_MINUTE:
        return JSONResponse(
            status_code=429,
            content={
                "error": "Rate limit exceeded",
                "detail": "Too many requests. Please retry later.",
                "retry_after": _WINDOW_SECONDS,
                "status_code": 429,
                "request_id": getattr(request.state, "request_id", None),
            },
            headers={"Retry-After": str(_WINDOW_SECONDS)},
        )

    bucket.append(now)
    return await call_next(request)
