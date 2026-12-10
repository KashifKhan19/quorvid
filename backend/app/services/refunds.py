"""
Self-service refunds for credit packs.

Policy (what the Refund Policy page promises): an UNUSED credit pack can be refunded in full within
14 days, by the customer, from the Buy credits page -- no email, no waiting on us. Anything else
(credits already used, free signup/referral credits, older than 14 days) goes to support.

Mechanics (Paddle): refunds are approved by Paddle asynchronously, so the pack's credits are put on HOLD the
moment the customer asks (they cannot be spent while Paddle decides). Approval makes the hold permanent;
rejection releases it. The status flip is a single conditional UPDATE, so two clicks can't hold twice.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from ..config import Settings
from ..db import InsufficientCreditsError, credit_store
from . import paddle
from .billing import BillingError

REFUND_WINDOW_DAYS = 14
MAX_SELF_SERVICE_REFUNDS = 2  # per account, lifetime -- stops buy/refund cycling


def _net_credits_used_since(user_id: str, since_iso: str) -> int:
    """Credits consumed after `since`: spends minus credits returned for failed jobs."""
    used = 0
    for tx in credit_store.list_transactions(user_id, limit=5000):
        if (tx["created_at"] or "") < since_iso:
            continue
        if tx["reason"] == "spend":
            used += -tx["delta"]
        elif tx["reason"] == "refund":  # a failed job handing its credits back
            used -= tx["delta"]
    return used


def evaluate(purchase: dict, now: Optional[datetime] = None) -> tuple[bool, Optional[str]]:
    """(eligible, reason-if-not). Pure policy -- the same function backs the button's visibility and the
    server-side check when the button is pressed, so the browser can never skip a rule."""
    now = now or datetime.now(timezone.utc)
    status = purchase["status"]
    if status == "refunded":
        return False, "Refunded"
    if status == "refund_pending":
        return False, "Refund in progress"
    if status != "completed":
        return False, None
    if purchase.get("provider") != "paddle":
        return False, "Contact support to request a refund."
    try:
        age = now - datetime.fromisoformat(purchase["created_at"])
    except (ValueError, TypeError):
        return False, "Contact support to request a refund."
    if age > timedelta(days=REFUND_WINDOW_DAYS):
        return False, f"The {REFUND_WINDOW_DAYS}-day refund window has passed."
    if credit_store.count_self_service_refunds(purchase["user_id"]) >= MAX_SELF_SERVICE_REFUNDS:
        return False, "You've reached the self-service refund limit. Contact support."
    if _net_credits_used_since(purchase["user_id"], purchase["created_at"]) > 0:
        return False, "Credits from this pack have been used, so it can't be refunded automatically."
    if credit_store.get_balance(purchase["user_id"]) < purchase["credits"]:
        return False, "Some of these credits have been used, so it can't be refunded automatically."
    return True, None


async def request_refund(settings: Settings, user: dict, purchase_id: str) -> dict:
    purchase = credit_store.get_purchase(purchase_id)
    if purchase is None or purchase["user_id"] != user["id"]:
        raise BillingError("Purchase not found.")
    eligible, reason = evaluate(purchase)
    if not eligible:
        raise BillingError(reason or "This purchase can't be refunded.")

    # Claim it atomically BEFORE touching credits: only one concurrent request wins.
    if not credit_store.try_begin_refund(purchase_id, source="self", held=purchase["credits"]):
        raise BillingError("A refund for this purchase is already in progress.")
    try:
        credit_store.deduct(user["id"], purchase["credits"], reason="refund_hold", reference=purchase_id)
    except InsufficientCreditsError as exc:
        credit_store.revert_refund(purchase_id)
        raise BillingError("Some of these credits have been used, so it can't be refunded automatically.") from exc

    try:
        result = await paddle.request_adjustment(settings, purchase)
    except BillingError:
        paddle.release_hold(credit_store.get_purchase(purchase_id))  # Paddle never saw it: give the credits back
        raise
    if result.get("status") == "approved":
        paddle.finalize(credit_store.get_purchase(purchase_id))
        return {"status": "refunded", "message": "Refunded. The money returns to your original payment method."}
    return {
        "status": "requested",
        "message": "Refund requested. Your credits are on hold while the payment provider processes it; "
                   "the money returns to your original payment method.",
    }
