"""
Shared FastAPI dependencies for the job-creating/job-listing routers -- pulled out
here so every router (videos, images, avatar, lipsync, slideshow, audio, audio_tools,
translate, repurpose) wires auth/quota/ownership the same way instead of repeating it.
"""

from __future__ import annotations

from typing import Optional

from fastapi import Depends, HTTPException, Request

from .config import get_settings
from .services import admin_auth
from .services.auth import check_quota, get_session_user, require_user

def ensure_feature(name: str) -> None:
    """Refuses a request for a feature this deployment has switched off (Settings.DISABLED_FEATURES)."""
    if name in get_settings().disabled_features:
        raise HTTPException(404, "This feature isn't available.")


async def current_user(request: Request) -> dict:
    """Any signed-in user (or the LOCAL_USER fallback when auth isn't configured).
    Use on read endpoints (list/get) that need identity for ownership filtering but
    don't create a job -- no quota check, since nothing is being consumed."""
    return require_user(request, get_settings())


async def current_user_with_quota(request: Request) -> dict:
    """Same as current_user, plus a free-tier quota check. Use on every endpoint that
    creates a job -- raises 429 if this account has hit its daily limit."""
    settings = get_settings()
    user = require_user(request, settings)
    check_quota(settings, user)
    return user


async def session_user(request: Request) -> dict:
    """A real browser sign-in, never an API key -- for managing keys and anything else a key must not touch."""
    user = get_session_user(request, get_settings())
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


# The owner-only admin (see services/admin_auth.py). Deliberately NOT based on a normal signed-in account: nobody who
# signs in to the public app can be an admin, and there is no code that makes one.
require_admin = admin_auth.require_admin


def owner_filter(user: dict) -> Optional[str]:
    """What to pass as JobStore.list(user_id=...): admins (and the local/no-auth user,
    who is always an admin) see every job, everyone else sees only their own."""
    return None if user.get("is_admin") else user["id"]


def ensure_owns(record: dict, user: dict) -> None:
    """Raise 404 (not 403 -- avoids confirming a job id exists to someone who can't see
    it) unless this user created the job, is an admin, or the job predates accounts
    (user_id is None on rows written before this migration -- treated as accessible
    rather than orphaned)."""
    owner = record.get("user_id")
    if owner is not None and owner != user["id"] and not user.get("is_admin"):
        raise HTTPException(404, "job not found")
