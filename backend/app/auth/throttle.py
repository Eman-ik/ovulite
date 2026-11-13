"""Sign-in throttling (SRS FR1.22, SEC-12; security review P4; PLAN step 2.5).

Failed sign-ins are counted per client address and per username over the last minute. Past the limit (10 a minute by
default, OVULITE_SIGN_IN_ATTEMPTS_PER_MINUTE) the next attempt is refused with 429 and a Retry-After header, before any
password is checked. A successful sign-in costs nothing, so staff who sign in correctly are never slowed.

The account lockout (five failures, FR1.6) protects one account; this protects the many: one address trying passwords
across usernames, or many addresses trying one username.

Delays increase for an address that keeps coming back (FR1.22): the first time it reaches the limit it waits a minute,
and each time it reaches it again within 15 minutes the wait doubles, up to 15 minutes. A username never waits more
than the minute, so failures sent from elsewhere cannot keep a real user out for long (FR1.22's acceptance rule);
the account lockout ends by itself after OVULITE_LOCKOUT_MINUTES, and administrators are alerted to lockouts.

Sign-up counts every attempt (each one creates an account request); token refresh, Google sign-in and invitation
links count only the refused ones.

The counts live in this process's memory. That is right for the single backend process production runs today; more
than one process would need a shared store (Redis), and each would otherwise count on its own.
"""
import math
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from app.services.client_address import client_address

WINDOW_SECONDS = 60
MAX_BLOCK_SECONDS = 15 * 60
STRIKES_FORGOTTEN_AFTER = 15 * 60
_SWEEP_ABOVE = 10_000


def attempts_per_minute() -> int:
    """OVULITE_SIGN_IN_ATTEMPTS_PER_MINUTE, 10 by default (SRS Appendix F); a value that is not a whole number keeps it."""
    try:
        return max(1, int(os.getenv("OVULITE_SIGN_IN_ATTEMPTS_PER_MINUTE", "10")))
    except ValueError:
        return 10


class _Window:
    """Timestamps of counted attempts per key, over a sliding minute."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        # Per address: (blocked until, times it reached the limit, when it last did).
        self._blocks: dict[str, tuple[float, int, float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        events = self._events[key]
        while events and now - events[0] >= WINDOW_SECONDS:
            events.popleft()
        if not events:
            del self._events[key]
            return deque()
        return events

    def wait(self, keys: list[str], limit: int, now: float) -> int:
        """Seconds until every key is under the limit again; 0 when an attempt may go ahead now."""
        with self._lock:
            wait = 0.0
            for key in keys:
                events = self._recent(key, now)
                if len(events) >= limit:
                    wait = max(wait, events[len(events) - limit] + WINDOW_SECONDS - now)
                block = self._blocks.get(key)
                if block is not None:
                    wait = max(wait, block[0] - now)
            return math.ceil(wait) if wait > 0 else 0

    def note(self, keys: list[str], now: float, limit: int) -> None:
        with self._lock:
            if len(self._events) > _SWEEP_ABOVE:  # keys from addresses never seen again
                for key in list(self._events):
                    self._recent(key, now)
                for key, (_, _, last) in list(self._blocks.items()):
                    if now - last > STRIKES_FORGOTTEN_AFTER:
                        del self._blocks[key]
            for key in keys:
                events = self._events[key]
                events.append(now)
                if "|address|" in key and len(self._recent(key, now)) >= limit:
                    _, strikes, last = self._blocks.get(key, (0.0, 0, now))
                    strikes = strikes + 1 if now - last <= STRIKES_FORGOTTEN_AFTER else 1
                    block = min(WINDOW_SECONDS * 2 ** (strikes - 1), MAX_BLOCK_SECONDS)
                    self._blocks[key] = (now + block, strikes, now)
                    events.clear()  # the block now holds this address back; its count starts again after it

    def clear(self) -> None:
        with self._lock:
            self._events.clear()
            self._blocks.clear()


_window = _Window()


def _keys(request: Request, action: str, username: str | None) -> list[str]:
    keys = [f"{action}|address|{client_address(request)}"]
    if username and username.strip():
        keys.append(f"{action}|user|{username.strip().lower()}")
    return keys


def refuse_if_throttled(request: Request, action: str, username: str | None = None) -> None:
    """429 with Retry-After when this address, or this username, has used up its attempts for the minute."""
    wait = _window.wait(_keys(request, action, username), attempts_per_minute(), time.monotonic())
    if wait:
        raise HTTPException(
            status_code=429,
            detail=f"Too many attempts. Try again in {wait} seconds.",
            headers={"Retry-After": str(wait)},
        )


def note_attempt(request: Request, action: str, username: str | None = None) -> None:
    """Count one attempt against this address and, when given, this username."""
    _window.note(_keys(request, action, username), time.monotonic(), attempts_per_minute())


def reset_throttle() -> None:
    """Forget every count (tests; a restart does the same)."""
    _window.clear()
