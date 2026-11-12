"""The address a request came from (SRS FR1.22, SEC-12; security review P4).

`X-Forwarded-For` is written by whoever sends the request, so it is believed only when the request reaches the server
through a proxy named in OVULITE_TRUSTED_PROXIES (comma-separated addresses; in production, the Caddy proxy). The
rate limiter, the sign-in throttle and the audit log used to take the header from anyone, so a client could choose the
address it was counted and recorded under.
"""
import os

from starlette.requests import HTTPConnection


def trusted_proxies() -> set[str]:
    """The proxies whose X-Forwarded-For is believed. Read on each call, so a test or a restart can change it."""
    return {value.strip() for value in os.getenv("OVULITE_TRUSTED_PROXIES", "").split(",") if value.strip()}


def client_address(request: HTTPConnection | None) -> str:
    """The client's address: the connection's peer, or, behind a trusted proxy, the nearest address it forwarded."""
    if request is None or request.client is None:
        return "unknown"
    peer = request.client.host
    proxies = trusted_proxies()
    if peer not in proxies:
        return peer
    hops = [hop.strip() for hop in request.headers.get("x-forwarded-for", "").split(",") if hop.strip()]
    # Walk back from the hop nearest this server: the first address that is not one of our proxies is the client.
    # Anything further left was written by the client itself and proves nothing.
    for hop in reversed(hops):
        if hop not in proxies:
            return hop
    return peer
