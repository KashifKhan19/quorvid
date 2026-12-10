"""
Raw request-flood protection -- distinct from the per-user daily generation quota
in services/auth.py (that one only limits how many JOBS a signed-in account can
create per day; this one limits how many HTTP requests any single IP can make per
minute, signed in or not, so a script can't hammer the login endpoint or just
flood the server generally).

In-memory, per-process, sliding-window-ish (fixed window, reset every WINDOW_SECONDS)
-- intentionally simple rather than pulling in Redis: this app runs as a single
uvicorn process (see worker.py's in-process queue for the same philosophy), so
per-process state is genuinely all there is. If this is ever run with multiple
worker processes behind a load balancer, each process enforces its own limit
independently (effectively N times looser) -- acceptable for this app's scale, but
worth knowing if that changes.
"""

from __future__ import annotations

import random
import time
from collections import defaultdict

from fastapi import Request
from fastapi.responses import JSONResponse

from .config import get_settings

WINDOW_SECONDS = 60
DEFAULT_LIMIT = 300  # generous ceiling -- exists to stop floods/scripts; job polling (several jobs at ~2s each) and shared office/campus IPs must fit comfortably
AUTH_LIMIT = 20  # tighter: login/verify endpoints are the ones worth brute-force protection

# path prefix -> (limit per window). Checked in order, first match wins; anything
# unmatched falls through to DEFAULT_LIMIT.
_PATH_LIMITS = [
    # Read-only calls the app makes on every page load -- not brute-forceable, so they get the
    # general limit. Listed BEFORE the "/api/auth/" catch-all because first match wins.
    ("/api/admin/login", 10),  # the owner signs in rarely; this plus the lockout in services/admin_auth.py
    ("/api/auth/config", DEFAULT_LIMIT),
    ("/api/auth/me", DEFAULT_LIMIT),
    # Everything else under /api/auth (login start/callback, Turnstile verify, logout, admin
    # user management) is the part worth brute-force protection.
    ("/api/auth/", AUTH_LIMIT),
]

_buckets: dict[str, list[float]] = defaultdict(list)


def _limit_for(path: str) -> int:
    return _scope_for(path)[1]


def _scope_for(path: str) -> tuple[str, int]:
    """(bucket scope, limit). Each scope has its OWN counter: previously one counter per IP
    was compared against the strict auth limit, so ordinary use (video polling, stats, page
    loads -- 20+ requests a minute) locked a signed-in user out of /api/auth/* entirely."""
    for prefix, limit in _PATH_LIMITS:
        if path.startswith(prefix):
            return prefix, limit
    return "general", DEFAULT_LIMIT


def _client_ip(request: Request) -> str:
    # Behind a reverse proxy (the recommended production setup -- see README),
    # request.client.host is the PROXY's own IP for every single request, which
    # would collapse every real user into one shared bucket -- one heavy user
    # exhausts the limit for everyone else behind the same proxy. Only trust
    # X-Forwarded-For when TRUST_PROXY_HEADERS is explicitly turned on, which
    # should only happen when there's exactly ONE reverse proxy directly in front
    # of this app (nginx's own default $proxy_add_x_forwarded_for APPENDS to
    # whatever a client already sent, it does not overwrite it) -- so with one
    # trusted hop, take the LAST entry (the one that proxy itself appended, which
    # it can only ever set to the real TCP peer it saw), never the first (fully
    # client-controlled, trivially spoofed). This breaks down if there's more than
    # one hop between the client and that proxy -- there isn't, in this app's own
    # docker-compose/nginx setup.
    settings = get_settings()
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


async def rate_limit_middleware(request: Request, call_next):
    if not request.url.path.startswith("/api/"):
        return await call_next(request)  # static/media files aren't rate-limited here

    if random.random() < 0.002:  # ~every 500 requests, not on every single one
        _prune_idle_buckets()

    scope, limit = _scope_for(request.url.path)
    key = f"{_client_ip(request)}|{scope}"
    now = time.monotonic()

    bucket = _buckets[key]
    cutoff = now - WINDOW_SECONDS
    while bucket and bucket[0] < cutoff:
        bucket.pop(0)

    if len(bucket) >= limit:
        return JSONResponse(
            status_code=429,
            content={"detail": "Too many requests — please slow down and try again in a moment."},
        )

    bucket.append(now)
    return await call_next(request)


def _prune_idle_buckets() -> None:
    """Reclaims memory for IPs that have gone quiet -- without this, `_buckets`
    would grow forever (one entry per distinct IP ever seen) since a bucket that's
    been fully pruned down to an empty list otherwise just sits there. Called
    opportunistically rather than on a timer -- see the periodic call site below."""
    cutoff = time.monotonic() - WINDOW_SECONDS
    for key in [k for k, v in _buckets.items() if not v or v[-1] < cutoff]:
        del _buckets[key]
