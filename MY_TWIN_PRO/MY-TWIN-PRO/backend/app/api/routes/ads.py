"""Ads routes remain safely disabled until verified AdMob SSV is configured.

A client-side rewarded-ad callback is not evidence of a completed impression.
No points, energy, passes, or ad-view records may be granted before the backend
validates the provider's signed server-side verification callback.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.dependencies.auth import get_current_user_id, get_user_tier

router = APIRouter(prefix="/api/ads", tags=["ads"])


class AdRewardRequest(BaseModel):
    ad_type: str = "energy"
    ad_platform: str = "admob"
    capability: str = "general"


@router.get("/status")
async def status(
    user_id: str = Depends(get_current_user_id),
    tier: str = Depends(get_user_tier),
):
    # Product UI must not offer rewarded inventory before provider onboarding
    # and server-side callback verification are complete.
    return {
        "watched_today": 0,
        "remaining_today": 0,
        "max_daily_ads": 0,
        "can_watch": False,
        "energy_left": 0,
        "capability_left": 0,
        "tier": tier,
        "ads_available": False,
        "reason": "AD_PROVIDER_NOT_CONFIGURED",
    }


@router.post("/reward")
async def claim_reward(
    req: AdRewardRequest,
    user_id: str = Depends(get_current_user_id),
    tier: str = Depends(get_user_tier),
):
    # Deliberately do not trust the mobile SDK callback or client-supplied
    # ad_platform/ad_type. Enable only after AdMob SSV signature validation,
    # replay protection, and idempotent reward settlement are implemented.
    raise HTTPException(503, "AD_REWARD_VERIFICATION_NOT_CONFIGURED")
