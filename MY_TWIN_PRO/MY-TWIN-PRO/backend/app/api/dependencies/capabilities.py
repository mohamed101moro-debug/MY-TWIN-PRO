"""Reusable server-side capability gates based on the authenticated profile tier."""
from fastapi import Depends

from app.api.dependencies.auth import get_current_user_id
from app.features.economy.tier_gate import assert_feature
from app.infrastructure.database.supabase_client import get_db


def require_feature_flag(flag: str):
    async def _require(user_id: str = Depends(get_current_user_id)) -> str:
        await assert_feature(user_id, get_db(), flag)
        return user_id
    return _require
