"""
Refer-a-friend: my referral link + how it's performed so far. The actual
attribution (referred_by) and reward (referral_bonus credits, referee discount)
happen in services/auth.py (signup) and services/billing.py (first purchase) --
this file is just the read-only "how am I doing" surface.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..config import get_settings
from ..db import credit_store, user_store
from ..deps import current_user
from ..models import ReferralInfoResponse

router = APIRouter(prefix="/api/referrals", tags=["referrals"])


@router.get("/me", response_model=ReferralInfoResponse)
async def my_referral_info(user: dict = Depends(current_user)):
    settings = get_settings()
    code = user.get("referral_code") or ""
    link = f"{settings.FRONTEND_URL.rstrip('/')}/?ref={code}" if code else ""

    referred = [u for u in user_store.list(limit=10000) if u.get("referred_by") == user["id"]]
    purchased = sum(1 for u in referred if u.get("referral_reward_granted"))
    earned = sum(
        tx["delta"] for tx in credit_store.list_transactions(user["id"], limit=10000)
        if tx["reason"] == "referral_bonus"
    )
    return ReferralInfoResponse(
        referral_code=code,
        referral_link=link,
        referred_signups=len(referred),
        referred_purchases=purchased,
        credits_earned=earned,
        reward_percent=credit_store.get_config_int("referral_reward_percent", 0),
        discount_percent=credit_store.get_config_int("referral_discount_percent", 0),
    )
