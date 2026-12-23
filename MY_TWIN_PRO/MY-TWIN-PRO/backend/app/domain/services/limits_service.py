"""Atomic per-user daily limits backed by PostgreSQL as the source of truth."""
import logging
from datetime import datetime, timezone
from typing import Dict, Tuple

from app.infrastructure.cache.cache_service import get, set as cache_set
from app.infrastructure.database.supabase_client import get_db

logger = logging.getLogger(__name__)


def _get_today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _rpc_integer(data) -> int:
    value = data
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, dict):
        value = next(iter(value.values()), None)
    if value is None:
        raise RuntimeError("daily_usage_rpc_returned_empty")
    return int(value)


async def check_message_limit(uid: str, tier: str) -> Tuple[bool, int]:
    """Atomically consume one daily message in PostgreSQL."""
    from app.domain.services.tier_service import get_daily_messages

    today = _get_today()
    limit = get_daily_messages(tier)
    if limit <= 0:
        return False, 0
    if limit >= 9999:
        return True, limit

    try:
        consumed = _rpc_integer(get_db().rpc(
            "consume_daily_message",
            {"p_user_id": uid, "p_limit": limit},
        ).execute().data)
        if consumed < 0:
            return False, 0
        cache_set(f"msg:{uid}:{today}", consumed, 86400)
        return True, max(0, limit - consumed)
    except Exception as exc:
        logger.error("Atomic daily message usage failed (%s)", type(exc).__name__)
        raise RuntimeError("USAGE_COUNTER_UNAVAILABLE") from exc


async def check_feature_usage(uid: str, tier: str, feature: str) -> Tuple[bool, int]:
    """Atomically consume one daily feature unit; client caches are never authoritative."""
    from app.domain.services.tier_service import get_feature_limit, get_tier_features

    features = get_tier_features(tier)
    if feature in features and not features[feature]:
        return False, 0

    limit = get_feature_limit(tier, feature)
    if limit <= 0:
        return False, 0
    if limit >= 9999:
        return True, limit

    today = _get_today()
    try:
        consumed = _rpc_integer(get_db().rpc(
            "consume_daily_feature",
            {
                "p_user_id": uid,
                "p_feature": feature,
                "p_limit": limit,
            },
        ).execute().data)
        if consumed < 0:
            return False, 0
        cache_set(f"feat:{uid}:{feature}:{today}", consumed, 86400)
        return True, max(0, limit - consumed)
    except Exception as exc:
        logger.error("Atomic daily feature usage failed (%s)", type(exc).__name__)
        raise RuntimeError("FEATURE_COUNTER_UNAVAILABLE") from exc


def get_usage_summary(uid: str, tier: str) -> Dict:
    """Read daily usage from PostgreSQL, falling back to cache only on read failure."""
    from app.domain.services.tier_service import get_daily_messages, get_all_feature_limits

    today = _get_today()
    msg_limit = get_daily_messages(tier)
    all_feature_limits = get_all_feature_limits()
    usage_by_type: Dict[str, int] = {}

    try:
        rows = (
            get_db().table("daily_usage")
            .select("usage_type,count")
            .eq("user_id", uid)
            .eq("date", today)
            .execute()
        ).data or []
        usage_by_type = {
            str(row.get("usage_type") or ""): int(row.get("count") or 0)
            for row in rows
        }
    except Exception as exc:
        logger.warning("Daily usage summary DB read failed (%s)", type(exc).__name__)
        usage_by_type["messages"] = int(get(f"msg:{uid}:{today}") or 0)
        for feature in all_feature_limits:
            usage_by_type[f"feature:{feature}"] = int(
                get(f"feat:{uid}:{feature}:{today}") or 0
            )

    msg_used = usage_by_type.get("messages", 0)
    cache_set(f"msg:{uid}:{today}", msg_used, 86400)
    feature_usage = {}
    for feature, tier_limits in all_feature_limits.items():
        used = usage_by_type.get(f"feature:{feature}", 0)
        limit = int(tier_limits.get(tier, 0))
        cache_set(f"feat:{uid}:{feature}:{today}", used, 86400)
        if used > 0 or limit > 0:
            feature_usage[feature] = {
                "used": used,
                "limit": limit,
                "remaining": max(0, limit - used),
            }

    return {
        "messages": {
            "used": msg_used,
            "limit": msg_limit,
            "remaining": max(0, msg_limit - msg_used),
        },
        "features": feature_usage,
    }


async def reset_daily_usage(user_id: str):
    """Prune historical daily counters; today's counters remain intact."""
    today = _get_today()
    try:
        get_db().table("daily_usage").delete().eq("user_id", user_id).lt("date", today).execute()
        logger.debug("Daily usage reset for user")
    except Exception as exc:
        logger.warning("Daily usage cleanup failed (%s)", type(exc).__name__)


logger.info("Limits Service initialized — atomic PostgreSQL counters")
