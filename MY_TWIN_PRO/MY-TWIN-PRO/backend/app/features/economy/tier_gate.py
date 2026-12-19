"""TierGate — atomic server-side daily message consumption."""
import logging
from fastapi import HTTPException

logger = logging.getLogger("tier_gate")
_CACHE = {}


def _pricing():
    from app.api.routes.economy_routes import PRICING
    return PRICING


def gating_for_tier(tier: str) -> dict:
    return next((item["gating"] for item in _pricing() if item["tier"] == tier), _pricing()[0]["gating"])


async def get_gating(uid: str, db) -> dict:
    import time
    now = time.time()
    hit = _CACHE.get(uid)
    if hit and now - hit[0] < 60:
        return hit[1]
    tier = "free"
    try:
        result = db.table("profiles").select("tier").eq("id", uid).single().execute()
        tier = (result.data or {}).get("tier") or "free"
    except Exception as exc:
        logger.warning("Tier lookup failed closed (%s)", type(exc).__name__)
        raise HTTPException(503, "SUBSCRIPTION_STATE_UNAVAILABLE") from exc
    gating = gating_for_tier(tier)
    _CACHE[uid] = (now, gating)
    return gating


async def assert_feature(uid: str, db, key: str):
    gating = await get_gating(uid, db)
    if not gating.get(key, False):
        raise HTTPException(402, {"error": "UPGRADE_REQUIRED", "feature": key})


async def assert_daily_cap(uid: str, db):
    gating = await get_gating(uid, db)
    cap = int(gating.get("messages_per_day", 15))
    if cap >= 999:
        return
    try:
        result = db.rpc("consume_daily_message", {"p_user_id": uid, "p_limit": cap}).execute()
        consumed = result.data
        if isinstance(consumed, list):
            consumed = consumed[0] if consumed else None
        if isinstance(consumed, dict):
            consumed = next(iter(consumed.values()), None)
        if consumed is None:
            raise RuntimeError("daily_usage_rpc_returned_empty")
        if int(consumed) < 0:
            raise HTTPException(429, {"error": "DAILY_LIMIT", "limit": cap})
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Atomic daily usage failed (%s)", type(exc).__name__)
        raise HTTPException(503, "USAGE_COUNTER_UNAVAILABLE") from exc


async def memory_days(uid: str, db) -> int:
    gating = await get_gating(uid, db)
    return int(gating.get("memory_days", 7))
