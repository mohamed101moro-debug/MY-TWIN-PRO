"""TierGate — effective, expiry-aware server-side feature and usage gates."""
import logging
import time
from datetime import datetime, timezone
from fastapi import HTTPException

logger = logging.getLogger("tier_gate")
_CACHE = {}
_CACHE_TTL_SECONDS = 10


def _pricing():
    from app.api.routes.economy_routes import PRICING
    return PRICING


def gating_for_tier(tier: str) -> dict:
    return next((item["gating"] for item in _pricing() if item["tier"] == tier), _pricing()[0]["gating"])


async def get_gating(uid: str, db=None) -> dict:
    now = time.time()
    hit = _CACHE.get(uid)
    if hit:
        created_at, cached_gating, expiry_epoch = hit
        if now - created_at < _CACHE_TTL_SECONDS and (expiry_epoch is None or now < expiry_epoch):
            return cached_gating

    # Resolve the effective tier, not profiles.tier: expired subscriptions and
    # expired trials must fall back to Free before any protected operation.
    try:
        from app.domain.billing.subscription_service import get_user_subscription
        subscription = await get_user_subscription(uid)
        tier = subscription.get("tier", "free") if subscription.get("is_active") else "free"
        expires_at = subscription.get("expires_at")
        expiry_epoch = None
        if expires_at:
            expiry_dt = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
            expiry_epoch = expiry_dt.timestamp()
            if expiry_epoch <= now:
                tier = "free"
    except Exception as exc:
        logger.warning("Effective tier lookup failed closed (%s)", type(exc).__name__)
        raise HTTPException(503, "SUBSCRIPTION_STATE_UNAVAILABLE") from exc

    gating = {**gating_for_tier(tier), "_tier": tier}
    ttl = _CACHE_TTL_SECONDS
    if expiry_epoch is not None:
        ttl = min(ttl, max(0, expiry_epoch - now))
    if ttl > 0:
        _CACHE[uid] = (now, gating, expiry_epoch)
    else:
        _CACHE.pop(uid, None)
    return gating


async def assert_feature(uid: str, db, key: str):
    gating = await get_gating(uid, db)
    if not gating.get(key, False):
        raise HTTPException(402, {"error": "UPGRADE_REQUIRED", "feature": key})


async def assert_daily_cap(uid: str, db):
    gating = await get_gating(uid, db)
    tier = str(gating.get("_tier") or "free")
    try:
        from app.domain.services.limits_service import check_message_limit
        allowed, remaining = await check_message_limit(uid, tier)
        if not allowed:
            raise HTTPException(429, {"error": "DAILY_LIMIT", "remaining": remaining})
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Atomic daily usage failed (%s)", type(exc).__name__)
        raise HTTPException(503, "USAGE_COUNTER_UNAVAILABLE") from exc


async def memory_days(uid: str, db) -> int:
    gating = await get_gating(uid, db)
    return int(gating.get("memory_days", 7))
