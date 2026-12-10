"""
Paddle (merchant of record) as the payment provider: checkout, webhook fulfillment, refunds,
and the customer billing portal. Mirrors services/billing.py (Stripe) and reuses its referral
reward logic, so credits/referrals/refunds behave identically whichever provider is active.

Flow: the server creates a Paddle *transaction* (one credit pack, price set per request so the
referral discount and admin-edited prices apply) -> the browser opens Paddle's payment box with
that transaction id (Paddle.js + a client-side token) -> Paddle charges the card and handles tax ->
credits are granted from EITHER a signature-verified webhook OR the browser asking us to confirm,
in which case we re-fetch the transaction from Paddle ourselves rather than trusting the browser.
Both paths run the same idempotent fulfill(), so a purchase can never be credited twice.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import sqlite3
import time
from typing import Optional

import httpx

from ..config import Settings
from ..db import credit_store, user_store
from .billing import BillingError, _maybe_reward_referrer, _has_completed_purchase

logger = logging.getLogger("app.paddle")

_PAID_STATUSES = {"paid", "completed"}
_WEBHOOK_TOLERANCE_SECONDS = 300  # Paddle's SDK uses 5s; a few minutes tolerates clock drift without enabling long replays


def _base(settings: Settings) -> str:
    return "https://api.paddle.com" if settings.PADDLE_ENVIRONMENT == "live" else "https://sandbox-api.paddle.com"


def _headers(settings: Settings) -> dict:
    return {"Authorization": f"Bearer {settings.PADDLE_API_KEY}", "Paddle-Version": "1", "Content-Type": "application/json"}


async def _request(settings: Settings, method: str, path: str, **kwargs) -> dict:
    """One Paddle API call. Raises BillingError with a safe message on any failure."""
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.request(method, f"{_base(settings)}{path}", headers=_headers(settings), **kwargs)
    except httpx.HTTPError as exc:
        logger.error("Paddle %s %s failed: %s", method, path, exc)
        raise BillingError("Couldn't reach the payment provider. Please try again in a moment.") from exc
    if resp.status_code >= 400:
        try:
            err = resp.json().get("error", {})
        except Exception:  # noqa: BLE001
            err = {}
        logger.error("Paddle %s %s -> %s %s: %s", method, path, resp.status_code, err.get("code"), err.get("detail"))
        raise BillingError(_friendly(err.get("code")), code=err.get("code"))
    return resp.json()


def _friendly(code: Optional[str]) -> str:
    if code == "transaction_default_checkout_url_not_set":
        return "Payments aren't fully set up yet (default payment link missing in Paddle)."
    return "The payment provider couldn't complete that request. Please try again."


# --- checkout --------------------------------------------------------------------------

async def create_transaction(settings: Settings, user: dict, package: dict) -> dict:
    """Creates the Paddle transaction for one credit pack and returns what the browser needs."""
    discount_percent = 0
    if user.get("referred_by") and not _has_completed_purchase(user["id"]):
        discount_percent = credit_store.get_config_int("referral_discount_percent", 0)
    unit_amount = package["price_cents"]
    if discount_percent:
        unit_amount = round(unit_amount * (100 - discount_percent) / 100)

    body: dict = {
        "items": [{
            "quantity": 1,
            "price": {
                "name": package["name"],
                "description": f"{package['name']} — {package['credits']} credits",
                "unit_price": {"amount": str(unit_amount), "currency_code": "USD"},
                "product": {
                    "name": "Quorvid credits", "description": "Prepaid credits for Quorvid",
                    "tax_category": "standard",
                },
            },
        }],
        # Only OUR server can set this (the browser just opens the transaction by id), so it is
        # safe to trust when the transaction comes back completed.
        "custom_data": {
            "user_id": user["id"], "package_id": package["id"], "credits": str(package["credits"]),
            "price_cents": str(unit_amount), "discount_percent": str(discount_percent),
        },
    }
    if user.get("paddle_customer_id"):
        body["customer_id"] = user["paddle_customer_id"]
    data = (await _request(settings, "POST", "/transactions", json=body))["data"]
    return {
        "provider": "paddle", "transaction_id": data["id"], "client_token": settings.PADDLE_CLIENT_TOKEN,
        "environment": settings.PADDLE_ENVIRONMENT, "email": user.get("email"),
    }


# --- fulfillment (shared by webhook and browser-confirm) --------------------------------------

def fulfill(txn: dict) -> bool:
    """Credits the account for a paid transaction. Idempotent and race-safe: the purchases table's
    UNIQUE transaction id means that if the webhook and the browser confirmation arrive together,
    exactly one of them inserts the row and grants the credits. Returns True if THIS call granted."""
    if txn.get("status") not in _PAID_STATUSES:
        return False
    txn_id = txn["id"]
    if credit_store.is_purchase_recorded(txn_id):
        return False

    meta = txn.get("custom_data") or {}
    user_id = meta.get("user_id")
    credits = int(meta.get("credits", 0) or 0)
    if not user_id or credits <= 0:
        logger.error("Paddle transaction %s completed with unusable custom_data: %r", txn_id, meta)
        return False
    user = user_store.get(user_id)
    if user is None:
        logger.error("Paddle transaction %s references unknown user %s", txn_id, user_id)
        return False

    try:
        credit_store.record_purchase(
            user_id=user_id, package_id=meta.get("package_id"), credits=credits,
            price_cents=int(meta.get("price_cents", 0) or 0), stripe_session_id=txn_id, status="completed",
            discount_percent=int(meta.get("discount_percent", 0) or 0), stripe_payment_intent=txn_id, provider="paddle",
        )
    except sqlite3.IntegrityError:
        return False  # the other path won the race
    credit_store.grant(user_id, credits, reason="purchase", reference=txn_id)
    customer_id = txn.get("customer_id")
    if customer_id and not user.get("paddle_customer_id"):
        user_store.update(user_id, paddle_customer_id=customer_id)
    logger.info("Fulfilled Paddle transaction %s: +%d credits for user %s", txn_id, credits, user_id)
    _maybe_reward_referrer(user)
    return True


async def confirm_transaction(settings: Settings, user: dict, transaction_id: str) -> dict:
    """Browser says 'I paid'. Don't take its word: fetch the transaction from Paddle, make sure it
    belongs to this user and is paid, then run the same fulfillment the webhook does."""
    if not transaction_id.startswith("txn_"):
        raise BillingError("Invalid transaction.")
    txn = (await _request(settings, "GET", f"/transactions/{transaction_id}"))["data"]
    if (txn.get("custom_data") or {}).get("user_id") != user["id"]:
        raise BillingError("That payment doesn't belong to this account.")
    granted = fulfill(txn)
    return {"status": txn.get("status"), "credited": granted or credit_store.is_purchase_recorded(transaction_id)}


# --- webhooks ------------------------------------------------------------------------------

def verify_webhook(settings: Settings, raw_body: bytes, signature_header: str, now: Optional[float] = None) -> bool:
    """Paddle-Signature: 'ts=...;h1=...' where h1 = HMAC-SHA256(secret, f'{ts}:{raw_body}')."""
    if not settings.PADDLE_WEBHOOK_SECRET or not signature_header:
        return False
    try:
        parts = dict(p.split("=", 1) for p in signature_header.split(";"))
        ts = parts["ts"]
    except (ValueError, KeyError):
        return False
    h1_values = [p.split("=", 1)[1] for p in signature_header.split(";") if p.startswith("h1=")]
    expected = hmac.new(settings.PADDLE_WEBHOOK_SECRET.encode(), ts.encode() + b":" + raw_body, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, h1) for h1 in h1_values):
        return False
    return abs((now or time.time()) - int(ts)) <= _WEBHOOK_TOLERANCE_SECONDS


def handle_event(event: dict) -> None:
    """Dispatch a verified webhook event. Idempotent via the stripe_events table (shared)."""
    event_id = event.get("event_id")
    if event_id and credit_store.is_event_processed(event_id):
        return
    etype = event.get("event_type")
    data = event.get("data") or {}
    if etype == "transaction.completed":
        fulfill(data)
    elif etype in ("adjustment.created", "adjustment.updated"):
        finalize_refund_if_approved(data)
    if event_id:
        credit_store.mark_event_processed(event_id)


# --- refunds -------------------------------------------------------------------------------

async def refund_purchase(settings: Settings, purchase: dict) -> dict:
    """Starts a full refund. Paddle may approve it later (sandbox: within ~10 minutes; live: after
    its review), so the credits are taken back when the approval is seen -- either via the
    adjustment webhook or by asking again here (this function re-checks if already pending)."""
    txn_id = purchase["stripe_payment_intent"] or purchase["stripe_session_id"]
    if purchase["status"] == "refund_pending":
        return await _check_refund(settings, purchase, txn_id)
    if purchase["status"] != "completed":
        raise BillingError(f"This purchase is already {purchase['status']}.")
    adj = await request_adjustment(settings, purchase, reason="Refund issued by Quorvid admin")
    credit_store.set_purchase_status(purchase["id"], "refund_pending")
    if adj.get("status") == "approved":
        return finalize(purchase)
    return {"refund_status": adj.get("status", "pending_approval"), "refunded_cents": 0, "credits_clawed_back": 0,
            "credits_granted": purchase["credits"], "message": "Refund requested. Paddle approves it shortly; click Refund again to check."}


async def request_adjustment(settings: Settings, purchase: dict, reason: str = "Refund requested by customer") -> dict:
    """Asks Paddle for a full refund of the purchase's transaction; returns the adjustment (with its status)."""
    txn_id = purchase["stripe_payment_intent"] or purchase["stripe_session_id"]
    return (await _request(settings, "POST", "/adjustments", json={
        "action": "refund", "type": "full", "transaction_id": txn_id, "reason": reason,
    }))["data"]


async def _check_refund(settings: Settings, purchase: dict, txn_id: str) -> dict:
    items = (await _request(settings, "GET", "/adjustments", params={"transaction_id": txn_id, "action": "refund"}))["data"]
    if any(a.get("status") == "approved" for a in items):
        return finalize(purchase)
    if items and all(a.get("status") == "rejected" for a in items):
        release_hold(purchase)
        return {"refund_status": "rejected", "refunded_cents": 0, "credits_clawed_back": 0,
                "credits_granted": purchase["credits"], "message": "Paddle declined the refund; the purchase is active again."}
    status = items[0].get("status") if items else "unknown"
    return {"refund_status": status, "refunded_cents": 0, "credits_clawed_back": 0, "credits_granted": purchase["credits"],
            "message": f"Refund is still {status.replace('_', ' ')}."}


def finalize_refund_if_approved(adjustment: dict) -> None:
    """Webhook path: money returned to the customer finishes the purchase's reversal -- a refund approved by
    Paddle (whether we asked for it or it was issued from Paddle's dashboard) or a CHARGEBACK (the customer
    disputed the payment with their bank; Paddle debits us automatically). Either way the credits come back,
    capped at what's left in the balance."""
    if adjustment.get("action") not in ("refund", "chargeback"):
        return
    status = adjustment.get("status")
    if status not in ("approved", "rejected"):
        return
    for purchase in credit_store.list_purchases(None, limit=1000):
        if purchase.get("stripe_payment_intent") != adjustment.get("transaction_id"):
            continue
        if status == "approved" and purchase["status"] in ("completed", "refund_pending"):
            finalize(purchase)
        elif status == "rejected" and purchase["status"] == "refund_pending" and purchase.get("credits_held"):
            release_hold(purchase)
        return


def finalize(purchase: dict) -> dict:
    """Marks refunded and takes the credits back (only as far as the balance allows). If the credits were
    already put on hold by a customer-requested refund, the hold simply becomes permanent."""
    fresh = credit_store.get_purchase(purchase["id"])
    if fresh["status"] == "refunded":  # already finalized by the other path
        return {"refund_status": "approved", "refunded_cents": fresh["price_cents"], "credits_clawed_back": 0,
                "credits_granted": fresh["credits"]}
    credit_store.mark_purchase_refunded(fresh["id"])
    if fresh.get("credits_held"):
        credit_store.clear_credits_held(fresh["id"])
        logger.info("Refunded Paddle purchase %s: %d held credits made permanent", fresh["id"], fresh["credits_held"])
        return {"refund_status": "approved", "refunded_cents": fresh["price_cents"],
                "credits_clawed_back": fresh["credits_held"], "credits_granted": fresh["credits"]}
    balance = credit_store.get_balance(fresh["user_id"])
    clawback = min(fresh["credits"], balance)
    if clawback > 0:
        credit_store.deduct(fresh["user_id"], clawback, reason="refund_clawback", reference=fresh["id"])
    logger.info("Refunded Paddle purchase %s: clawed back %d of %d credits", fresh["id"], clawback, fresh["credits"])
    return {"refund_status": "approved", "refunded_cents": fresh["price_cents"], "credits_clawed_back": clawback,
            "credits_granted": fresh["credits"]}


# --- customer portal -----------------------------------------------------------------------

async def create_portal_session(settings: Settings, user: dict) -> str:
    if not user.get("paddle_customer_id"):
        raise BillingError("No purchases yet — receipts appear here after your first purchase.")
    data = (await _request(settings, "POST", f"/customers/{user['paddle_customer_id']}/portal-sessions", json={}))["data"]
    return data["urls"]["general"]["overview"]


def release_hold(purchase: dict) -> None:
    """The refund didn't happen (Paddle rejected it, or never received it): give the held credits back and
    make the purchase active again."""
    fresh = credit_store.get_purchase(purchase["id"])
    if fresh["status"] != "refund_pending":
        return
    held = fresh.get("credits_held") or 0
    if held > 0:
        credit_store.grant(fresh["user_id"], held, reason="refund_hold_released", reference=fresh["id"])
    credit_store.revert_refund(fresh["id"])
    logger.info("Released %d held credits for purchase %s", held, fresh["id"])


async def sync_pending_refunds(settings: Settings, user_id: Optional[str] = None) -> int:
    """Finishes any refund Paddle has already decided, by asking Paddle -- so a refund completes even when no
    webhook ever reaches us (local testing, a missed delivery, a not-yet-configured destination). Safe to call
    often: it only touches purchases in 'refund_pending' and never raises. Returns how many it settled."""
    settled = 0
    for purchase in credit_store.list_purchases(user_id, limit=500):
        if purchase.get("provider") != "paddle" or purchase["status"] != "refund_pending":
            continue
        try:
            txn_id = purchase["stripe_payment_intent"] or purchase["stripe_session_id"]
            result = await _check_refund(settings, purchase, txn_id)
            if result.get("refund_status") in ("approved", "rejected"):
                settled += 1
        except Exception:  # noqa: BLE001 -- a Paddle hiccup must never break the page that triggered the sync
            logger.warning("Could not sync refund state for purchase %s", purchase["id"], exc_info=True)
    return settled
