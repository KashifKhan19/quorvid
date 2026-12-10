"""
Prepaid credits, sold via Stripe Checkout. Same optional-integration philosophy as
every other provider key in this app: if Stripe isn't configured, credit checks are
skipped entirely (nothing is gated) -- local dev never needs a real Stripe account.

Money never touches this app directly -- Checkout Sessions redirect the user to
Stripe's own hosted payment page, so raw card data is never seen, stored, or
transmitted by this codebase. Fulfillment (crediting the account) happens only from
a signature-verified webhook event, never from the client-side success redirect
alone (a user could hit that URL without actually paying -- Stripe's redirect is a
UX nicety, not proof of payment).
"""

from __future__ import annotations

import logging
from typing import Optional

import stripe

from ..config import Settings
from ..db import credit_store, user_store

logger = logging.getLogger("app.billing")


def _client(settings: Settings) -> stripe.StripeClient:
    return stripe.StripeClient(settings.STRIPE_SECRET_KEY)


def create_checkout_session(settings: Settings, user: dict, package: dict, frontend_url: str) -> str:
    """Returns the Stripe-hosted Checkout URL to redirect the browser to. Applies the
    referral discount automatically if this user was referred and hasn't already
    completed a purchase (checked by the caller before invoking this)."""
    client = _client(settings)

    discount_percent = 0
    if user.get("referred_by") and not _has_completed_purchase(user["id"]):
        discount_percent = credit_store.get_config_int("referral_discount_percent", 0)

    unit_amount = package["price_cents"]
    if discount_percent:
        unit_amount = round(unit_amount * (100 - discount_percent) / 100)

    # Reuse the Stripe Customer from an earlier purchase (so receipts/portal show one history);
    # otherwise let Checkout create one. `customer` and `customer_email` can not be combined.
    customer_fields = (
        {"customer": user["stripe_customer_id"]} if user.get("stripe_customer_id")
        else {"customer_email": user["email"], "customer_creation": "always"}
    )
    session = client.v1.checkout.sessions.create(
        {
            "mode": "payment",
            **customer_fields,
            # A real invoice/receipt PDF per purchase, visible in the billing portal.
            "invoice_creation": {"enabled": True},
            "client_reference_id": user["id"],
            "line_items": [
                {
                    "quantity": 1,
                    "price_data": {
                        "currency": "usd",
                        "unit_amount": unit_amount,
                        "product_data": {
                            "name": f"{package['name']} -- {package['credits']} credits",
                        },
                    },
                }
            ],
            "metadata": {
                "user_id": user["id"],
                "package_id": package["id"],
                "credits": str(package["credits"]),
                "price_cents": str(unit_amount),
                "discount_percent": str(discount_percent),
            },
            "success_url": f"{frontend_url.rstrip('/')}/?purchase=success",
            "cancel_url": f"{frontend_url.rstrip('/')}/?purchase=cancelled",
        }
    )
    return session.url


class BillingError(Exception):
    """A problem worth showing the caller verbatim (never contains secrets)."""

    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        self.code = code


def create_portal_session(settings: Settings, user: dict, return_url: str) -> str:
    """Stripe's hosted customer portal: receipts/invoices and payment-method management.
    Needs a Stripe Customer, which exists once the user has completed a purchase."""
    if not user.get("stripe_customer_id"):
        raise BillingError("No purchases yet — receipts appear here after your first purchase.")
    session = _client(settings).v1.billing_portal.sessions.create(
        {"customer": user["stripe_customer_id"], "return_url": return_url}
    )
    return session.url


def refund_purchase(settings: Settings, purchase_id: str) -> dict:
    """Refunds a completed purchase in Stripe (full amount) and takes the credits back.
    Money first: if Stripe refuses, nothing changes here. Credits are clawed back only as far
    as the balance allows (credits already spent can not be un-spent), so the admin sees exactly
    how many were recovered. A referral bonus already paid out is NOT reversed."""
    purchase = credit_store.get_purchase(purchase_id)
    if purchase is None:
        raise BillingError("Purchase not found.")
    if purchase.get("provider", "stripe") != "stripe":
        raise BillingError("This purchase was made through a different payment provider.")
    if purchase["status"] != "completed":
        raise BillingError(f"This purchase is already {purchase['status']}.")
    if not purchase.get("stripe_payment_intent"):
        raise BillingError(
            "This purchase has no Stripe payment on record (made before refunds were supported) — "
            "refund it in the Stripe Dashboard."
        )

    _client(settings).v1.refunds.create({"payment_intent": purchase["stripe_payment_intent"]})
    credit_store.mark_purchase_refunded(purchase_id)

    balance = credit_store.get_balance(purchase["user_id"])
    clawback = min(purchase["credits"], balance)
    if clawback > 0:
        credit_store.deduct(purchase["user_id"], clawback, reason="refund_clawback", reference=purchase_id)
    logger.info(
        "Refunded purchase %s: %d cents, clawed back %d of %d credits",
        purchase_id, purchase["price_cents"], clawback, purchase["credits"],
    )
    return {"refunded_cents": purchase["price_cents"], "credits_clawed_back": clawback, "credits_granted": purchase["credits"]}


def _has_completed_purchase(user_id: str) -> bool:
    return any(p["status"] == "completed" for p in credit_store.list_purchases(user_id))


def construct_event(settings: Settings, payload: bytes, sig_header: str) -> stripe.Event:
    """Raises stripe.SignatureVerificationError if the request isn't genuinely from
    Stripe -- callers must not process the event without this succeeding first."""
    return stripe.Webhook.construct_event(payload, sig_header, settings.STRIPE_WEBHOOK_SECRET)


def fulfill_checkout_session(event: stripe.Event) -> None:
    """Credits the account for a completed Checkout Session. Idempotent: safe to call
    twice for the same event (Stripe's webhook delivery is at-least-once) -- the
    second call is a no-op, checked via stripe_events before any credit/purchase
    record is written."""
    if credit_store.is_event_processed(event.id):
        logger.info("Stripe event %s already processed, skipping", event.id)
        return

    session = event.data.object
    if credit_store.is_purchase_recorded(session.id):
        # Extra belt-and-suspenders check keyed on the session itself, in case the
        # event-id check ever gets bypassed (e.g. a manual replay) -- a session should
        # only ever be fulfilled once regardless of how many events reference it.
        credit_store.mark_event_processed(event.id)
        return

    meta = session.metadata or {}
    user_id = meta.get("user_id")
    package_id = meta.get("package_id")
    credits = int(meta.get("credits", 0))
    price_cents = int(meta.get("price_cents", session.amount_total or 0))
    discount_percent = int(meta.get("discount_percent", 0))

    if not user_id or credits <= 0:
        logger.error("Stripe session %s completed with unusable metadata: %r", session.id, meta)
        credit_store.mark_event_processed(event.id)
        return

    user = user_store.get(user_id)
    if user is None:
        logger.error("Stripe session %s references unknown user_id %s", session.id, user_id)
        credit_store.mark_event_processed(event.id)
        return

    credit_store.record_purchase(
        user_id=user_id, package_id=package_id, credits=credits, price_cents=price_cents,
        stripe_session_id=session.id, status="completed", discount_percent=discount_percent,
        stripe_payment_intent=getattr(session, "payment_intent", None) or None,
    )
    customer_id = getattr(session, "customer", None)
    if customer_id and not user.get("stripe_customer_id"):
        user_store.update(user_id, stripe_customer_id=customer_id)
    credit_store.grant(user_id, credits, reason="purchase", reference=session.id)
    logger.info("Fulfilled Stripe session %s: +%d credits for user %s", session.id, credits, user_id)

    _maybe_reward_referrer(user)

    credit_store.mark_event_processed(event.id)


def _maybe_reward_referrer(referee: dict) -> None:
    """First completed purchase by a referred user grants their referrer a bonus --
    only once per referee (referral_reward_granted flag), so repeat purchases by the
    same referee don't pay out again."""
    referrer_id = referee.get("referred_by")
    if not referrer_id or referee.get("referral_reward_granted"):
        return

    referrer = user_store.get(referrer_id)
    if referrer is None:
        return

    # This is the referee's first (this) completed purchase, since _maybe_reward_referrer
    # only runs from fulfill_checkout_session right after recording it -- count check
    # guards against the (very unlikely) case of two purchases completing concurrently.
    completed = [p for p in credit_store.list_purchases(referee["id"]) if p["status"] == "completed"]
    if len(completed) != 1:
        return

    purchase = completed[0]
    percent = credit_store.get_config_int("referral_reward_percent", 0)
    if percent <= 0:
        return
    bonus = round(purchase["credits"] * percent / 100)
    if bonus <= 0:
        return

    credit_store.grant(referrer_id, bonus, reason="referral_bonus", reference=referee["id"])
    user_store.update(referee["id"], referral_reward_granted=True)
    logger.info("Referral bonus: +%d credits to %s for referring %s", bonus, referrer_id, referee["id"])
