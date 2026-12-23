"""Capability Gate — حوكمة القدرات حسب الباقة والطاقة وساعات الفتح.
قاعدة: القدرات تُكتشف بالنية، وتُفتح بالطاقة أو بالساعة، ولا تُعلن أبدًا."""
from datetime import datetime, timezone
from app.infrastructure.database.supabase_client import get_db

TIER_CAPS = {
    "free":    {"daily_capability_ads": 2, "energy_ads": 3},
    "plus":    {"daily_capability_ads": 2, "energy_ads": 2},
    "premium": {"daily_capability_ads": 0, "energy_ads": 0},
    "pro":     {"daily_capability_ads": 0, "energy_ads": 0},
    "yearly":  {"daily_capability_ads": 0, "energy_ads": 0},
}

CAPABILITY_TIERS = {
    "study": "free", "dream": "plus", "business": "plus", "creator": "plus",
    "code_lab": "premium", "image_lab": "premium", "smart_home": "premium",
    "task_manager": "free", "life_coach": "plus",
}

LEVEL = {"free": 0, "plus": 1, "premium": 2, "pro": 3, "yearly": 4}

async def can_use_capability(user_id: str, tier: str, capability: str) -> dict:
    """Fail-closed capability authorization using the effective server-resolved tier.

    The caller supplies the tier returned by get_user_tier(), which validates the
    active subscription against the database. Do not replace it with JWT metadata,
    a stale cache entry, or a direct profiles.tier read.
    """
    required_tier = CAPABILITY_TIERS.get(capability)
    if not user_id or required_tier is None:
        return {"allowed": False, "reason": "invalid_identity_or_capability"}
    if LEVEL.get(tier, 0) < LEVEL[required_tier]:
        return {"allowed": False, "reason": "tier_locked"}

    try:
        db = get_db()
        active = db.table("capability_passes").select("id").eq("user_id", user_id) \
            .eq("capability", capability).gt(
                "expires_at", datetime.now(timezone.utc).isoformat()
            ).execute()
        if active.data:
            return {"allowed": True, "reason": "pass_active"}

        energy = db.table("twin_internal_states").select("energy_level") \
            .eq("user_id", user_id).maybe_single().execute()
        level = (energy.data or {}).get("energy_level", 0.5) if energy.data else 0.5
        if level <= 0.15:
            return {"allowed": False, "reason": "energy_low"}
        return {"allowed": True, "reason": "energy_ok"}
    except Exception:
        # If entitlement/energy state cannot be verified, deny the protected capability.
        return {"allowed": False, "reason": "service_unavailable"}
