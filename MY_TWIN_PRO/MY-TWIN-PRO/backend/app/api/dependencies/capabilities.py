"""Reusable server-side capability and daily quota dependencies."""
from fastapi import Depends, HTTPException

from app.api.dependencies.auth import get_current_user_id, get_user_tier
from app.features.economy.tier_gate import assert_feature
from app.infrastructure.database.supabase_client import get_db
from app.domain.services.limits_service import check_feature_usage


def require_feature_flag(flag: str):
    async def _require(user_id: str = Depends(get_current_user_id)) -> str:
        await assert_feature(user_id, get_db(), flag)
        return user_id
    return _require


def require_daily_feature(feature: str):
    async def _consume(
        user_id: str = Depends(get_current_user_id),
        tier: str = Depends(get_user_tier),
    ) -> str:
        try:
            allowed, remaining = await check_feature_usage(user_id, tier, feature)
        except Exception as exc:
            raise HTTPException(503, "FEATURE_COUNTER_UNAVAILABLE") from exc
        if not allowed:
            raise HTTPException(
                429,
                {"error": "FEATURE_DAILY_LIMIT", "feature": feature, "remaining": remaining},
            )
        return user_id
    return _consume
