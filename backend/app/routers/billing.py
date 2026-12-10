"""
Credit packages, Stripe Checkout, and the webhook that actually fulfills a purchase.
See services/billing.py for the Stripe-facing logic; this file is just the HTTP surface.
"""

from __future__ import annotations

import logging
from typing import Literal, Optional

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..config import get_settings
from ..db import credit_store
from ..deps import current_user
from ..models import CheckoutSessionResponse, CreateCheckoutRequest, CreditPackageResponse
from ..db import job_store
from ..services import billing, paddle, pricing, refunds

router = APIRouter(prefix="/api/billing", tags=["billing"])
logger = logging.getLogger("app.routers.billing")


@router.get("/config")
async def billing_config():
    settings = get_settings()
    return {
        "billing_configured": settings.billing_configured,
        "purchases_open": settings.purchases_open,
        "provider": settings.payment_provider,
        "publishable_key": settings.STRIPE_PUBLISHABLE_KEY or None,
    }


@router.get("/packages", response_model=list[CreditPackageResponse])
async def list_packages():
    return credit_store.get_packages(active_only=True)


@router.get("/costs")
async def costs(user: dict = Depends(current_user)):
    """What each feature costs THIS user, so feature pages can show the price before the
    click. `charged` is false (and the UI shows nothing) when billing is off or the user is
    exempt (admin / local) -- same exemption rules as check_and_deduct_credits."""
    charged = get_settings().billing_configured and user["id"] != "local" and not user.get("is_admin")
    if not charged:
        return {"charged": False, "costs": {}, "items": []}
    rows = credit_store.get_costs()
    return {
        "charged": True,
        "costs": {c["feature_key"]: c["cost"] for c in rows},
        "items": [{"key": c["feature_key"], "label": c["label"], "cost": c["cost"]} for c in rows],
        "free": pricing.free_pool_status(user),
    }


class QuoteItem(BaseModel):
    script: Optional[str] = Field(None, max_length=200_000)


class QuoteRequest(BaseModel):
    """What the Generate button would cost for the settings currently on screen."""
    kind: Literal["video", "audio", "translation", "slideshow", "repurpose", "noise_removal", "voice_changer"]
    # video / audio
    mode: Literal["prompt", "script"] = "prompt"
    script: Optional[str] = Field(None, max_length=200_000)
    items: list[QuoteItem] = Field(default_factory=list, max_length=50)  # mass-produce: one entry per video
    target_duration_seconds: int = Field(60, ge=10, le=1800)
    voice: str = "auto"
    narration_quality: Literal["best", "fast"] = "best"
    visual_source: str = "auto"
    video_type: str = "explainer"
    music: bool = True
    music_style: str = "auto"
    # translation
    source_job_id: Optional[str] = None
    source_seconds: Optional[float] = Field(None, ge=0, le=36000)
    # repurpose
    num_shorts: int = Field(1, ge=1, le=10)


def _paid_after_pool(quotes: list, left: int) -> tuple[int, int]:
    """(credits to pay, credits the free daily pool covers) for jobs run one after another."""
    pay = covered = 0
    for q in quotes:
        take = min(q.credits, left) if q.free_eligible else 0
        left -= take
        covered += take
        pay += q.credits - take
    return pay, covered


@router.post("/quote")
async def quote(req: QuoteRequest, user: dict = Depends(current_user)):
    """Price of one action (or one batch) BEFORE it is run -- built by the same code that charges, so the
    number on screen is the number deducted. Free for admins / billing-off, like everything else."""
    settings = get_settings()
    if not pricing.is_charged(settings, user):
        return {"charged": False, "credits": 0, "lines": [], "premium_voice": pricing.uses_premium_voice(settings, req.voice)}

    free = pricing.free_pool_status(user)
    base = req.model_dump(include={"mode", "target_duration_seconds", "voice", "narration_quality", "visual_source", "video_type", "music", "music_style"})
    lines: list[dict] = []
    if req.kind == "audio":
        quotes = [pricing.audio_quote(settings, req.script or "", req.voice)]
    elif req.kind == "translation":
        seconds = req.source_seconds
        if req.source_job_id:
            record = job_store.get(req.source_job_id)
            if record and record.get("user_id") == user["id"]:
                seconds = record.get("duration_seconds") or seconds
        quotes = [pricing.translation_quote(settings, seconds or 60, req.voice)]
    elif req.kind in ("noise_removal", "voice_changer"):
        quotes = [pricing.audio_tool_quote(req.kind, req.source_seconds or 60)]
    elif req.kind == "slideshow":
        quotes = [pricing.slideshow_quote()]
    elif req.kind == "repurpose":
        quotes = [pricing.repurpose_quote(1)] * req.num_shorts  # each short is charged on its own
    else:
        scripts = [item.script for item in req.items] or [req.script]
        quotes = [pricing.video_quote(settings, {**base, "script": script}) for script in scripts]
    if len(quotes) == 1:
        lines = quotes[0].lines  # itemised only for a single job
    pay, covered = _paid_after_pool(quotes, free["left"])
    return {
        "charged": True, "credits": pay, "covered": covered, "lines": lines, "free": free, "jobs": len(quotes),
        "premium_voice": any(q.premium_voice for q in quotes),
    }


@router.get("/balance")
async def balance(user: dict = Depends(current_user)):
    return {"credit_balance": user["credit_balance"]}


@router.get("/history")
async def history(user: dict = Depends(current_user)):
    settings = get_settings()
    if settings.payment_provider == "paddle":
        await paddle.sync_pending_refunds(settings, user["id"])  # settle refunds Paddle already decided
    purchases = credit_store.list_purchases(user["id"], limit=100)
    for p in purchases:
        eligible, reason = refunds.evaluate(p)
        p["refund_eligible"], p["refund_note"] = eligible, reason
    return {
        "transactions": credit_store.list_transactions(user["id"], limit=100), "purchases": purchases,
        "free": pricing.free_pool_status(user), "free_used": credit_store.free_pool_history(user["id"]),
    }


@router.post("/purchases/{purchase_id}/refund")
async def request_refund(purchase_id: str, user: dict = Depends(current_user)):
    """Customer asks for a refund of an unused pack (see services/refunds.py for the policy)."""
    settings = get_settings()
    if settings.payment_provider != "paddle":
        raise HTTPException(400, "Not available.")
    try:
        return await refunds.request_refund(settings, user, purchase_id)
    except billing.BillingError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/checkout", response_model=CheckoutSessionResponse)
async def create_checkout(req: CreateCheckoutRequest, user: dict = Depends(current_user)):
    settings = get_settings()
    if not settings.purchases_open:
        raise HTTPException(400, "Buying credits isn't open yet. It will be soon.")
    package = credit_store.get_package(req.package_id)
    if package is None or not package["active"]:
        raise HTTPException(404, "That credit package isn't available.")
    if settings.payment_provider == "paddle":
        try:
            return CheckoutSessionResponse(**await paddle.create_transaction(settings, user, package))
        except billing.BillingError as exc:
            raise HTTPException(502, str(exc)) from exc
    try:
        url = billing.create_checkout_session(settings, user, package, settings.FRONTEND_URL)
    except stripe.error.StripeError as exc:  # noqa: BLE001 -- Stripe's own SDK error hierarchy
        logger.error("Stripe checkout session creation failed: %s", exc)
        raise HTTPException(502, "Couldn't start checkout right now — please try again in a moment.") from exc
    return CheckoutSessionResponse(checkout_url=url)


class ConfirmPaddleRequest(BaseModel):
    transaction_id: str


@router.post("/paddle/confirm")
async def paddle_confirm(req: ConfirmPaddleRequest, user: dict = Depends(current_user)):
    """The browser's payment box finished. We re-fetch the transaction from Paddle (never trusting the
    browser) and credit the account if it's paid -- the same fulfillment the webhook runs, so it can
    never double-credit, and credits arrive even if the webhook is slow or not configured yet."""
    settings = get_settings()
    if settings.payment_provider != "paddle" or not settings.purchases_open:
        raise HTTPException(400, "Not available.")
    try:
        return await paddle.confirm_transaction(settings, user, req.transaction_id)
    except billing.BillingError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/paddle/webhook")
async def paddle_webhook(request: Request):
    settings = get_settings()
    if not settings.PADDLE_WEBHOOK_SECRET or not settings.purchases_open:
        raise HTTPException(400, "Webhook isn't configured.")
    raw = await request.body()
    if not paddle.verify_webhook(settings, raw, request.headers.get("paddle-signature", "")):
        logger.warning("Rejected Paddle webhook with an invalid signature")
        raise HTTPException(400, "Invalid signature.")
    import json as _json
    try:
        event = _json.loads(raw)
    except ValueError as exc:
        raise HTTPException(400, "Invalid payload.") from exc
    try:
        paddle.handle_event(event)
    except Exception:  # noqa: BLE001
        # 500 on purpose: Paddle retries non-2xx deliveries, and handling is idempotent.
        logger.exception("Failed to process Paddle event %s", event.get("event_id"))
        raise HTTPException(500, "Internal error processing this event.")
    return {"received": True}


@router.post("/portal")
async def billing_portal(user: dict = Depends(current_user)):
    """Link to Stripe's hosted portal (receipts, invoices, payment methods)."""
    settings = get_settings()
    if not settings.billing_configured:
        raise HTTPException(400, "Billing isn't set up on this server yet.")
    if settings.payment_provider == "paddle":
        try:
            return {"url": await paddle.create_portal_session(settings, user)}
        except billing.BillingError as exc:
            raise HTTPException(400, str(exc)) from exc
    try:
        url = billing.create_portal_session(settings, user, settings.FRONTEND_URL)
    except billing.BillingError as exc:
        raise HTTPException(400, str(exc)) from exc
    except stripe.error.StripeError as exc:  # noqa: BLE001
        logger.error("Stripe portal session creation failed: %s", exc)
        raise HTTPException(502, "Couldn't open the billing page right now — please try again in a moment.") from exc
    return {"url": url}


@router.post("/webhook")
async def stripe_webhook(request: Request):
    settings = get_settings()
    if not settings.stripe_configured:
        raise HTTPException(400, "Billing isn't configured.")
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")
    try:
        event = billing.construct_event(settings, payload, sig_header)
    except (stripe.error.SignatureVerificationError, ValueError) as exc:
        logger.warning("Rejected webhook request with invalid signature: %s", exc)
        raise HTTPException(400, "Invalid signature.") from exc

    if event.type == "checkout.session.completed":
        try:
            billing.fulfill_checkout_session(event)
        except Exception:  # noqa: BLE001
            # Deliberately a 500, not swallowed -- Stripe retries non-2xx webhook
            # responses with backoff over the following days, and fulfill_checkout_session
            # is idempotent (stripe_events + the purchases unique constraint), so letting
            # Stripe retry a transient failure (a DB hiccup, etc.) is the correct recovery
            # path rather than silently losing the fulfillment.
            logger.exception("Failed to fulfill checkout session for event %s", event.id)
            raise HTTPException(500, "Internal error processing this event.")

    return {"received": True}
