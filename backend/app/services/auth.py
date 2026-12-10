"""
Google sign-in + session cookies + the per-user usage quota. Same optional-
integration philosophy as every provider key elsewhere in this app: if
GOOGLE_CLIENT_ID/SECRET aren't set, `require_user()` hands back a single
synthetic local user and nothing is gated -- local development never needs
real Google credentials. Set both to actually require sign-in.
"""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import HTTPException, Request

from ..api_context import current_api_key
from ..config import Settings
from ..db import InsufficientCreditsError, api_key_store, credit_store, job_store, user_store

logger = logging.getLogger("app.auth")

SESSION_COOKIE = "session"
SESSION_MAX_AGE = 60 * 60 * 24 * 30  # 30 days

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

# The single implicit account used whenever GOOGLE_CLIENT_ID/SECRET aren't set --
# preserves every existing behavior (no login wall, unlimited local use) exactly as
# it's always been. Never actually stored in the users table.
LOCAL_USER = {
    "id": "local", "email": "local@localhost", "name": "Local user", "picture": None,
    "is_admin": True, "disabled": False, "daily_quota": None,
    "credit_balance": 0, "referral_code": None, "referred_by": None, "referral_reward_granted": False,
}

# A fresh signing key generated once per process if SESSION_SECRET_KEY isn't set --
# fine for local dev (sessions just don't survive a restart), but a real deployment
# MUST set a persistent SESSION_SECRET_KEY or every restart logs everyone out.
_EPHEMERAL_SECRET = secrets.token_urlsafe(48)


def _serializer(settings: Settings):
    from itsdangerous import URLSafeTimedSerializer
    key = settings.SESSION_SECRET_KEY or _EPHEMERAL_SECRET
    return URLSafeTimedSerializer(key, salt="vidforge-session")


def create_session_token(settings: Settings, user_id: str) -> str:
    return _serializer(settings).dumps({"purpose": "session", "user_id": user_id})


def _read_session_token(settings: Settings, token: str) -> Optional[str]:
    try:
        data = _serializer(settings).loads(token, max_age=SESSION_MAX_AGE)
        return data.get("user_id") if data.get("purpose") == "session" else None
    except Exception:  # noqa: BLE001 -- itsdangerous raises several distinct exceptions for a bad/expired/tampered token, all mean "not logged in"
        return None


# Two short-lived (10 min) signed cookies used only during the login handshake itself:
# one proves the Turnstile challenge was actually solved (so the Google login redirect
# can't be reached by a script skipping straight past the human check), the other is a
# standard OAuth CSRF `state` value round-tripped through Google. Both use the same
# serializer with a `purpose` tag rather than separate salts -- simpler, and the tag
# already prevents one token type being replayed as the other.
def create_short_lived_token(settings: Settings, purpose: str, **payload) -> str:
    return _serializer(settings).dumps({"purpose": purpose, **payload})


def read_short_lived_token(settings: Settings, purpose: str, token: Optional[str]) -> Optional[dict]:
    if not token:
        return None
    try:
        data = _serializer(settings).loads(token, max_age=600)
    except Exception:  # noqa: BLE001
        return None
    return data if data.get("purpose") == purpose else None


def google_login_url(settings: Settings, state: str) -> str:
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_URL}?{httpx.QueryParams(params)}"


async def exchange_code_for_user(settings: Settings, code: str) -> dict:
    """Trades an OAuth code for the signed-in Google account's id/email/name/picture."""
    async with httpx.AsyncClient(timeout=15) as client:
        token_resp = await client.post(GOOGLE_TOKEN_URL, data={
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
            "grant_type": "authorization_code",
        })
        token_resp.raise_for_status()
        access_token = token_resp.json()["access_token"]

        info_resp = await client.get(GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
        info_resp.raise_for_status()
        return info_resp.json()  # {sub, email, name, picture, ...}


async def verify_turnstile(settings: Settings, token: str, remote_ip: Optional[str]) -> bool:
    if not settings.turnstile_configured:
        return True  # not configured -- same fail-open pattern as every optional integration
    if not token:
        return False
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(TURNSTILE_VERIFY_URL, data={
            "secret": settings.TURNSTILE_SECRET_KEY,
            "response": token,
            **({"remoteip": remote_ip} if remote_ip else {}),
        })
    try:
        body = resp.json()
    except Exception:  # noqa: BLE001
        logger.warning("Turnstile siteverify returned a non-JSON response (HTTP %s)", resp.status_code)
        return False
    if not body.get("success"):
        # Cloudflare says exactly why (e.g. invalid-input-secret, timeout-or-duplicate,
        # invalid-input-response) -- without logging it a failure here is undiagnosable.
        logger.warning("Turnstile verification rejected: codes=%s hostname=%s", body.get("error-codes"), body.get("hostname"))
    return bool(body.get("success"))


# What an API key (used by AI assistants such as Claude) may do. Everything else -- buying credits, refunds,
# deleting things, minting more keys, the admin area -- needs a normal signed-in browser session.
_API_KEY_RULES = (
    ("/api/videos", {"GET", "POST"}), ("/api/images", {"GET", "POST"}), ("/api/audio", {"GET", "POST"}),
    ("/api/audio-tools", {"GET", "POST"}), ("/api/ai-video", {"GET", "POST"}), ("/api/slideshow", {"GET", "POST"}),
    ("/api/translate", {"GET", "POST"}), ("/api/repurpose", {"GET", "POST"}),
    ("/api/voices", {"GET"}), ("/api/caption-styles", {"GET"}), ("/api/templates", {"GET"}), ("/api/music", {"GET"}),
    ("/api/capabilities", {"GET"}), ("/api/auth/me", {"GET"}),
    ("/api/billing/balance", {"GET"}), ("/api/billing/costs", {"GET"}), ("/api/billing/quote", {"POST"}),
)


def _api_key_may(method: str, path: str) -> bool:
    for prefix, methods in _API_KEY_RULES:
        if (path == prefix or path.startswith(prefix + "/")) and method.upper() in methods:
            return True
    return False


def _cookie_user(request: Request, settings: Settings) -> Optional[dict]:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    user_id = _read_session_token(settings, token)
    if not user_id:
        return None
    user = user_store.get(user_id)
    if user is None or user["disabled"]:
        return None
    return user


def get_current_user(request: Request, settings: Settings) -> Optional[dict]:
    """None if not signed in. Returns LOCAL_USER unconditionally when auth isn't
    configured -- see the module docstring. A `Authorization: Bearer qv_...` header is a personal API key
    (what an AI assistant uses): it acts as that user, only for the actions in _API_KEY_RULES, and remembers
    the key for this request (current_api_key) so its daily spending limit can be enforced."""
    current_api_key.set(None)
    if not settings.auth_configured:
        return LOCAL_USER
    header = request.headers.get("authorization", "")
    if header.startswith("Bearer qv_"):
        key = api_key_store.find_active(header[len("Bearer "):].strip())
        if key is None:
            return None
        if not _api_key_may(request.method, request.url.path):
            raise HTTPException(403, "API keys can't be used for this action. Use the Quorvid website instead.")
        user = user_store.get(key["user_id"])
        if user is None or user["disabled"]:
            return None
        api_key_store.touch(key["id"])
        current_api_key.set(key)
        return user
    return _cookie_user(request, settings)


def get_session_user(request: Request, settings: Settings) -> Optional[dict]:
    """Browser sign-in only (never an API key). For things an API key must not do, like creating more keys."""
    if not settings.auth_configured:
        return None
    return _cookie_user(request, settings)


def require_user(request: Request, settings: Settings) -> dict:
    user = get_current_user(request, settings)
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


def check_quota(settings: Settings, user: dict) -> None:
    """Raises a clean 429 if this user has hit their free-tier daily limit. Admins and
    the local (auth-not-configured) user are never limited. A per-user daily_quota
    overrides the global DEFAULT_DAILY_QUOTA -- set via the admin panel/API for anyone
    the owner has a separate arrangement with (0 = unlimited)."""
    if user["id"] == "local" or user.get("is_admin"):
        return
    quota = user.get("daily_quota")
    quota = settings.DEFAULT_DAILY_QUOTA if quota is None else quota
    if quota <= 0:
        return  # 0/negative = explicitly unlimited for this account
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")
    used = job_store.count_since(user["id"], since)
    if used >= quota:
        raise HTTPException(429, f"You've used your {quota} free generations for today. Contact us to keep going.")


def check_and_deduct_credits(
    settings: Settings, user: dict, feature_key: str, multiplier: int = 1, amount: Optional[int] = None,
) -> int:
    """Deducts this feature's credit cost from the user's balance BEFORE the job is
    allowed to start -- raises a clean 402 (Payment Required) if they can't afford it.
    Returns how many credits were actually charged (0 if nothing was) so the caller can
    record it on the job -- that's what lets a failed job be refunded exactly.
    Admins and the local (auth-not-configured) user are never charged, same exemption
    as check_quota. A no-op entirely when billing isn't configured (no STRIPE keys set)
    -- credits exist as columns/tables either way, but nothing is actually gated on
    them until the owner turns billing on, same optional-integration pattern as
    everything else in this app.

    `amount` overrides the flat per-feature price -- used for jobs priced from their length/options
    (see services/pricing.py); `feature_key` is then only the label recorded in the ledger."""
    if not settings.billing_configured:
        return 0
    if user["id"] == "local" or user.get("is_admin"):
        return 0
    if amount is not None:
        cost = int(amount)
    else:
        try:
            cost = credit_store.get_cost(feature_key)
        except ValueError:
            logger.error("check_and_deduct_credits: no credit cost configured for '%s' -- not charging", feature_key)
            return 0
        cost *= max(1, multiplier)  # e.g. AI video is priced per 5 seconds of footage
    if cost <= 0:
        return 0
    key = current_api_key.get()
    if key is not None:  # an AI assistant is spending: stop at the key's own daily limit
        spent = api_key_store.spent_today(key["id"])
        if spent + cost > key["daily_limit"]:
            raise HTTPException(
                429,
                f"This API key has a daily limit of {key['daily_limit']} credits and has used {spent} today, so a "
                f"{cost}-credit action can't run. Raise the limit under Connect to Claude in the Quorvid app, or try tomorrow.",
            )
    try:
        credit_store.deduct(user["id"], cost, reason="spend", reference=feature_key)
    except InsufficientCreditsError as exc:
        raise HTTPException(
            402,
            f"This costs {exc.needed} credits and you have {exc.balance}. Buy more credits to continue.",
        ) from exc
    return cost


def check_and_deduct_credits_for_batch(
    settings: Settings, user: dict, feature_key: str, created: list[dict], amount: Optional[int] = None,
) -> int:
    """Same as check_and_deduct_credits, for one item of a multi-item batch. If this item
    can't be afforded, the items already created for the batch are cancelled (marked
    failed, which refunds what was charged for them) before the 402 propagates --
    otherwise they'd sit queued-but-never-started with their credits already spent."""
    try:
        return check_and_deduct_credits(settings, user, feature_key, amount=amount)
    except HTTPException:
        for record in created:
            job_store.update(
                record["id"], status="failed", message="Cancelled",
                error="Not enough credits to run the whole batch.",
            )
        raise
