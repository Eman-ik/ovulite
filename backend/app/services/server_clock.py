"""The server's clock (the review's N8, DEC-186).

Every date rule reads the server's own "today": a transfer, check or calving may not be in the future, and the worklist,
the bell and the orders' steps fall due by it. A server left in UTC is five hours behind Pakistan, and refused a transfer
dated today between midnight and 5 a.m. there (it happened on the demo). So in production the API does not start unless
``TZ`` names the organization's zone, and a zone at UTC is accepted only when ``OVULITE_ALLOW_UTC=true`` says the
organization really keeps UTC. Development and the tests run on the machine's own clock.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from typing import Mapping, Optional


class WrongClock(RuntimeError):
    """The API refuses to start on a clock that would put the organization's today on another day."""


def refusal(environ: Mapping[str, str], offset: Optional[timedelta]) -> Optional[str]:
    """Why the API must not start with this environment and this UTC offset, or None."""
    if (environ.get("ENVIRONMENT") or "").strip().lower() != "production":
        return None
    zone = (environ.get("TZ") or "").strip()
    if not zone:
        return ("TZ is not set while ENVIRONMENT=production: every date rule uses the server's today. Set TZ to the "
                "organization's zone (for example TZ=Asia/Karachi; scripts\\demo.ps1 sets the laptop's for the demo).")
    if offset == timedelta(0) and (environ.get("OVULITE_ALLOW_UTC") or "").strip().lower() != "true":
        return (f"TZ={zone} puts the server's today in UTC, which is not the organization's day before 5 a.m. in "
                "Pakistan. Set TZ to the organization's zone, or OVULITE_ALLOW_UTC=true if the organization keeps UTC.")
    return None


def check(environ: Mapping[str, str] = os.environ) -> None:
    reason = refusal(environ, datetime.now().astimezone().utcoffset())
    if reason:
        raise WrongClock(reason)
