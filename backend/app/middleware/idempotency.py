"""Pressing Save twice, or retrying after a timeout, never creates two records (SRS REL-9; Phase 2 step 31).

The browser sends ``Idempotency-Key`` with every write (``src/lib/api.ts``): the same key while the first is still
being sent, after it failed or timed out, or within seconds of its success (a second press); a new one for a new
submission. Here, for a signed-in user:

* a key not seen before is claimed (a row in ``submission_keys``) before the request runs; a successful answer is kept
  with it for a day, and a refused or failed one frees the key, so a corrected retry runs again;
* a key already answered gets that same answer again, marked ``Idempotent-Replayed: true``: nothing is saved twice;
* a key whose first request is still running is waited for (up to ``WAIT_SECONDS``), then answered the same way; two
  presses at the same moment race on the unique (user, key) row, and the database lets one through;
* the same key on another method or path is refused (422): a key names one submission.

The user is identified exactly as the endpoint would (``get_current_user``): a request that is not signed in, or whose
session was revoked, passes through untouched and gets the endpoint's own answer, so a replay never reaches anyone the
endpoint would refuse. Sign-in and session routes (``/auth/``) are left out: their answers are tokens.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app.database import get_db
from app.models.submission_key import SubmissionKey

KEY_HEADER = "Idempotency-Key"
REPLAYED_HEADER = "Idempotent-Replayed"
WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
SKIP_PREFIXES = ("/auth/",)
WAIT_SECONDS = 30.0
POLL_SECONDS = 0.25
KEEP = timedelta(days=1)
MAX_STORED_BYTES = 5 * 1024 * 1024
_KEY = re.compile(r"[A-Za-z0-9_-]{16,128}")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _error(request: Request, status: int, detail) -> JSONResponse:
    return JSONResponse({"detail": detail, "request_id": getattr(request.state, "request_id", None)}, status_code=status)


def _target(request: Request) -> str:
    query = request.url.query
    return request.url.path + (f"?{query}" if query else "")


def _session(request: Request):
    """The app's own database session (or the tests' override of it), closed by the caller."""
    return request.app.dependency_overrides.get(get_db, get_db)()


def _user(request: Request, db):
    from app.auth.dependencies import get_current_user

    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        return None
    try:
        return get_current_user(request, authorization.split(" ", 1)[1].strip(), db)
    except HTTPException:
        return None


def _replay(row: SubmissionKey) -> Response:
    return Response(content=row.response_body or b"", status_code=row.status_code, media_type=row.content_type,
                    headers={REPLAYED_HEADER: "true"})


def _claim(request: Request, key: str):
    """The claimed row's id, None to pass the request through, or the answer to give instead of running it."""
    sessions = _session(request)
    db = next(sessions)
    try:
        user = _user(request, db)
        if user is None:
            return None
        method, target = request.method, _target(request)
        deadline = time.monotonic() + WAIT_SECONDS
        while True:
            row = db.query(SubmissionKey).filter(SubmissionKey.user_id == user.user_id,
                                                 SubmissionKey.key == key).first()
            if row is None:
                db.query(SubmissionKey).filter(SubmissionKey.created_at < _now() - KEEP).delete(
                    synchronize_session=False)
                claimed = SubmissionKey(user_id=user.user_id, key=key, method=method, path=target, created_at=_now())
                db.add(claimed)
                try:
                    db.commit()
                    return claimed.submission_id
                except IntegrityError:  # pressed twice at the same moment: the other press holds the key
                    db.rollback()
                    continue
            if (row.method, row.path) != (method, target):
                return _error(request, 422, {"code": "idempotency_key_reused",
                                             "message": "This request's Idempotency-Key was used for another request."})
            if row.completed_at is not None:
                return _replay(row)
            if time.monotonic() >= deadline:
                return _error(request, 409, {"code": "submission_in_progress",
                                             "message": "This was already sent and is still being saved. Wait a "
                                                        "moment, then look for it before sending it again."})
            time.sleep(POLL_SECONDS)
            db.expire_all()
    finally:
        sessions.close()


def _finish(request: Request, submission_id: int, status: int | None, body: bytes | None, content_type: str | None):
    """Keep a successful answer with its key; free the key of a refused or failed one."""
    sessions = _session(request)
    db = next(sessions)
    try:
        row = db.get(SubmissionKey, submission_id)
        if row is None:
            return
        if status is None:
            db.delete(row)
        else:
            row.status_code, row.response_body, row.content_type = status, body, content_type
            row.completed_at = _now()
        db.commit()
    finally:
        sessions.close()


async def idempotency_middleware(request: Request, call_next):
    key = request.headers.get(KEY_HEADER)
    if not key or request.method not in WRITE_METHODS or request.url.path.startswith(SKIP_PREFIXES):
        return await call_next(request)
    if not _KEY.fullmatch(key):
        return _error(request, 422, {"code": "idempotency_key_invalid",
                                     "message": "Idempotency-Key must be 16 to 128 letters, digits, - or _."})
    claim = await run_in_threadpool(_claim, request, key)
    if claim is None:
        return await call_next(request)
    if isinstance(claim, Response):
        return claim
    try:
        response = await call_next(request)
    except BaseException:
        await run_in_threadpool(_finish, request, claim, None, None, None)
        raise
    if not 200 <= response.status_code < 300:
        await run_in_threadpool(_finish, request, claim, None, None, None)
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])
    keep = len(body) <= MAX_STORED_BYTES
    await run_in_threadpool(_finish, request, claim, response.status_code if keep else None, body if keep else None,
                            response.headers.get("content-type"))
    headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
    return Response(content=body, status_code=response.status_code, headers=headers, background=response.background)
