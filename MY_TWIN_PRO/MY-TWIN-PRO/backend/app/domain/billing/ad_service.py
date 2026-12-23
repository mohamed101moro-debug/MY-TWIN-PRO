"""Rewarded-ad service fail-closed contract.

Google AdMob onboarding and server-side verification are not configured.
Client callbacks must never create ad_view rows or grant energy/passes.
"""
from typing import Any, Dict


DAILY_AD_LIMIT = 0
ENERGY_RESTORE_PER_AD = 0.0


async def claim_ad_reward(
    user_id: str,
    ad_type: str = "rewarded",
    ad_platform: str = "google",
    pass_duration_minutes: int = 60,
) -> dict:
    return {
        "success": False,
        "code": "AD_REWARD_VERIFICATION_NOT_CONFIGURED",
        "message": "Rewarded ads are unavailable until server-side verification is configured.",
    }


async def get_ad_status(user_id: str) -> Dict[str, Any]:
    return {
        "watched_today": 0,
        "daily_limit": 0,
        "can_watch_more": False,
        "explorer_pass_active": False,
        "explorer_pass_expires_at": None,
        "tier": "free",
        "ads_required": False,
        "ads_available": False,
        "energy_per_ad": 0.0,
        "current_energy": None,
        "is_low_energy": False,
    }


logger_message = "Rewarded ads disabled: AdMob SSV is not configured."
