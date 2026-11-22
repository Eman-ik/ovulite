"""What a log may say about a request (SRS SEC-15; Phase 4f, DEC-134).

Passwords, tokens and whole records never reach a log. Bodies are never logged; a path is, so a path that carries a
secret is shown without it: an invitation's link (`/auth/invitations/<token>`, which signs someone up) became
`/auth/invitations/[token]`. Any other path segment that looks like a token (24 or more letters, digits, `-` or `_`,
with both letters and digits) is hidden the same way, so a route added later cannot leak one either. Queries are never
logged.
"""
from __future__ import annotations

import re

_INVITATION = re.compile(r"^(/auth/invitations/)[^/]+")
_TOKEN_LIKE = re.compile(r"^(?=[A-Za-z0-9_-]*[A-Za-z])(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{24,}$")


def loggable_path(path: str) -> str:
    """The path with any secret it carries replaced by `[token]`."""
    path = _INVITATION.sub(r"\1[token]", path or "")
    return "/".join("[token]" if _TOKEN_LIKE.match(part) else part for part in path.split("/"))
