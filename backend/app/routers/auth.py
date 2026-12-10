"""
Sign-in (Google), the human-verification gate in front of it (Cloudflare
Turnstile), session management, and a small admin surface for managing users
-- all optional/graceful-degrading the same way every provider key in this
app already is. See services/auth.py for the actual logic; this file is
just the HTTP surface.
"""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from ..config import get_settings
from ..db import credit_store, user_store
from ..models import AuthConfigResponse, TurnstileVerifyRequest, UserResponse
from ..services.auth import (
    SESSION_COOKIE,
    LOCAL_USER,
    create_session_token,
    create_short_lived_token,
    exchange_code_for_user,
    get_current_user,
    google_login_url,
    read_short_lived_token,
    verify_turnstile,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

HUMAN_COOKIE = "human_verified"
STATE_COOKIE = "oauth_state"


def _cookie_kwargs(settings) -> dict:
    # Secure requires HTTPS -- true whenever the deployed frontend/redirect URI is
    # https, which in practice means "true in any real deployment, false only for
    # plain-http localhost dev".
    secure = settings.GOOGLE_OAUTH_REDIRECT_URI.startswith("https://")
    return {"httponly": True, "samesite": "lax", "secure": secure}


@router.get("/config", response_model=AuthConfigResponse)
async def auth_config():
    settings = get_settings()
    return AuthConfigResponse(
        auth_configured=settings.auth_configured,
        turnstile_configured=settings.turnstile_configured,
        turnstile_site_key=settings.TURNSTILE_SITE_KEY or None,
        support_email=settings.SUPPORT_EMAIL or None,
    )


@router.get("/me")
async def me(request: Request):
    settings = get_settings()
    user = get_current_user(request, settings)
    if user is None:
        raise HTTPException(401, "Not signed in.")
    from ..services import pricing  # lazy: pricing imports db/auth too

    free = pricing.free_pool_status(user) if settings.billing_configured else {"left": 0, "per_day": 0}
    return UserResponse(**{
        k: user[k] for k in (
            "id", "email", "name", "picture", "is_admin", "daily_quota", "credit_balance", "referral_code", "referred_by",
        )
    }, free_daily_left=free["left"], free_daily_per_day=free["per_day"])


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@router.post("/turnstile-verify")
async def turnstile_verify(req: TurnstileVerifyRequest, request: Request, response: Response):
    settings = get_settings()
    ok = await verify_turnstile(settings, req.token, request.client.host if request.client else None)
    if not ok:
        raise HTTPException(400, "Verification failed — please try again.")
    token = create_short_lived_token(settings, "human")
    response.set_cookie(HUMAN_COOKIE, token, max_age=600, **_cookie_kwargs(settings))
    return {"ok": True}


@router.get("/google/login")
async def google_login(request: Request, response: Response, ref: str = ""):
    settings = get_settings()
    if not settings.auth_configured:
        raise HTTPException(400, "Sign-in isn't set up on this server yet.")

    if settings.turnstile_configured:
        human_token = request.cookies.get(HUMAN_COOKIE)
        if read_short_lived_token(settings, "human", human_token) is None:
            raise HTTPException(400, "Please complete the verification step first.")

    state = secrets.token_urlsafe(24)
    # The referral code (if any) rides through Google's own redirect round-trip inside
    # this same signed, short-lived token as the CSRF state -- simpler than a separate
    # cookie, and it's already exactly the right lifetime (only needed for this one
    # handshake). Only ever applied to a BRAND NEW account in the callback below, never
    # to an existing user signing back in.
    state_token = create_short_lived_token(settings, "oauth_state", state=state, ref=ref or None)
    redirect = RedirectResponse(google_login_url(settings, state))
    redirect.set_cookie(STATE_COOKIE, state_token, max_age=600, **_cookie_kwargs(settings))
    return redirect


@router.get("/google/callback")
async def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    settings = get_settings()
    frontend = settings.FRONTEND_URL.rstrip("/")

    if error or not code:
        return RedirectResponse(f"{frontend}/?login_error=1")

    state_token = request.cookies.get(STATE_COOKIE)
    stored = read_short_lived_token(settings, "oauth_state", state_token)
    if stored is None or stored.get("state") != state:
        return RedirectResponse(f"{frontend}/?login_error=1")

    try:
        info = await exchange_code_for_user(settings, code)
    except Exception:  # noqa: BLE001
        return RedirectResponse(f"{frontend}/?login_error=1")

    google_sub = info.get("sub")
    email = info.get("email", "")
    name = info.get("name") or email or "User"
    picture = info.get("picture")
    if not google_sub or not email:
        return RedirectResponse(f"{frontend}/?login_error=1")

    user = user_store.get_by_google_sub(google_sub)
    if user is None:
        referrer = None
        ref_code = stored.get("ref")
        if ref_code:
            referrer = user_store.get_by_referral_code(ref_code)
        user = user_store.create(
            google_sub, email, name, picture,
            referred_by=referrer["id"] if referrer else None,
        )
        bonus = credit_store.get_config_int("signup_bonus_credits", 0)
        if bonus > 0:
            credit_store.grant(user["id"], bonus, reason="signup_bonus")
            user = user_store.get(user["id"])  # re-fetch so the session below reflects the granted balance
    elif user["disabled"]:
        return RedirectResponse(f"{frontend}/?login_error=disabled")

    session_token = create_session_token(settings, user["id"])
    redirect = RedirectResponse(frontend)
    redirect.delete_cookie(STATE_COOKIE)
    redirect.set_cookie(SESSION_COOKIE, session_token, max_age=60 * 60 * 24 * 30, **_cookie_kwargs(settings))
    return redirect
