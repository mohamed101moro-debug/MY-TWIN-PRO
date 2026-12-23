"""Subscription service with non-recursive expiry enforcement."""
import logging
from typing import Dict, Any, Optional
from datetime import datetime, timezone, timedelta

from app.infrastructure.database.supabase_client import get_db

logger = logging.getLogger("subscription_service")

SUBSCRIPTION_PLANS = {
    "free": {
        "name": "Free", "price": 0, "messages": 15,
        "features": ["chat", "weather", "search", "translate", "summarize", "study", "content", "business", "code", "smart_home", "task_manager"],
    },
    "plus": {
        "name": "Plus", "price": 5.99, "messages": 50,
        "features": ["chat", "weather", "search", "translate", "summarize", "study", "content", "business", "code", "smart_home", "task_manager", "dreams", "coach"],
    },
    "premium": {
        "name": "Premium", "price": 14.99, "messages": 150,
        "features": ["chat", "weather", "search", "translate", "summarize", "study", "content", "business", "code", "smart_home", "task_manager", "dreams", "coach", "vision", "prediction", "proactive", "deep_search", "shadow_mode"],
    },
    "pro": {
        "name": "Pro", "price": 110, "messages": 500, "billing_period": "6_months",
        "features": ["chat", "weather", "search", "translate", "summarize", "study", "content", "business", "code", "smart_home", "task_manager", "dreams", "coach", "vision", "prediction", "proactive", "deep_search", "shadow_mode", "priority_inference"],
    },
    "yearly": {
        "name": "Yearly", "price": 149.99, "messages": 9999, "billing_period": "yearly",
        "features": ["chat", "weather", "search", "translate", "summarize", "study", "content", "business", "code", "smart_home", "task_manager", "dreams", "coach", "vision", "prediction", "proactive", "deep_search", "shadow_mode"],
    },
}


def _is_active(tier: str, expires_at: Optional[str]) -> bool:
    if tier == "free":
        return True
    if not expires_at:
        return False
    try:
        expiry = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
        return expiry > datetime.now(timezone.utc)
    except (TypeError, ValueError):
        return False


async def get_user_subscription(user_id: str) -> Dict[str, Any]:
    try:
        result = get_db().table("profiles").select(
            "tier,subscription_expires,subscription_id"
        ).eq("id", user_id).single().execute()
        row = result.data or {}
        stored_tier = str(row.get("tier") or "free")
        expires_at = row.get("subscription_expires")
        active = stored_tier in SUBSCRIPTION_PLANS and _is_active(stored_tier, expires_at)
        effective_tier = stored_tier if active else "free"

        if stored_tier != "free" and not active:
            try:
                get_db().table("profiles").update({"tier": "free"}).eq(
                    "id", user_id
                ).eq("tier", stored_tier).execute()
            except Exception as exc:
                logger.warning("Expired subscription tier normalization failed (%s)", type(exc).__name__)

        plan = SUBSCRIPTION_PLANS.get(effective_tier, SUBSCRIPTION_PLANS["free"]).copy()
        return {
            "tier": effective_tier,
            "stored_tier": stored_tier,
            "plan": plan,
            "expires_at": expires_at,
            "is_active": active,
            "subscription_id": row.get("subscription_id"),
        }
    except Exception as exc:
        logger.error("Subscription lookup failed (%s)", type(exc).__name__)
        return {
            "tier": "free",
            "stored_tier": "unknown",
            "plan": SUBSCRIPTION_PLANS["free"].copy(),
            "expires_at": None,
            "is_active": False,
            "subscription_id": None,
        }


async def check_subscription_active(user_id: str) -> bool:
    subscription = await get_user_subscription(user_id)
    return bool(subscription.get("is_active"))


async def upgrade_subscription(
    user_id: str,
    tier: str,
    duration_days: int = 30,
    expires_at: Optional[str] = None,
    subscription_id: Optional[str] = None,
) -> bool:
    if not user_id or tier not in SUBSCRIPTION_PLANS or tier == "free":
        return False
    if not isinstance(duration_days, int) or not 1 <= duration_days <= 400:
        return False
    try:
        if expires_at:
            expiry_dt = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
            if expiry_dt <= datetime.now(timezone.utc):
                return False
            expires = expiry_dt.astimezone(timezone.utc).isoformat()
        else:
            expires = (datetime.now(timezone.utc) + timedelta(days=duration_days)).isoformat()
        result = get_db().table("profiles").update({
            "tier": tier,
            "subscription_expires": expires,
            "subscription_id": subscription_id or f"sub_{user_id[:8]}_{tier}",
        }).eq("id", user_id).select("id").execute()
        if not result.data:
            return False
        try:
            from app.engine.energy.twin_energy_engine import twin_energy_engine
            await twin_energy_engine.restore_energy(user_id, amount=1.0, source="upgrade")
        except Exception as exc:
            logger.warning("Energy restore after subscription update failed (%s)", type(exc).__name__)
        try:
            from app.infrastructure.cache.cache_service import set as cache_set
            cache_set(f"tier:{user_id}", tier, 600)
        except Exception:
            pass
        try:
            from app.features.economy.tier_gate import _CACHE as tier_gate_cache
            tier_gate_cache.pop(user_id, None)
        except Exception:
            pass
        try:
            from app.memory.emotional.emotional_memory import store_emotional_memory
            await store_emotional_memory(
                user_id=user_id,
                expressed_text=f"تمت ترقية الاشتراك إلى {tier}",
                detected_emotion={"primary": "joy", "intensity": 0.9, "valence": 0.8},
                trigger="subscription_upgraded",
            )
        except Exception:
            pass
        logger.info("Subscription updated for %s to %s", user_id, tier)
        return True
    except Exception as exc:
        logger.error("Subscription upgrade failed (%s)", type(exc).__name__)
        return False


async def get_feature_access(user_id: str, feature: str) -> bool:
    subscription = await get_user_subscription(user_id)
    if not subscription.get("is_active", False):
        return False
    features = subscription.get("plan", {}).get("features", [])
    return "all" in features or feature in features


logger.info("Subscription Service initialized with strict expiry enforcement")
