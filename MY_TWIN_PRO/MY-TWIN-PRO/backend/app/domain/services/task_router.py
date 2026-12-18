"""Compatibility model selector backed by the canonical AI Gateway catalog."""
import logging
from datetime import datetime, timezone
from typing import Dict, List

from app.infrastructure.ai.ai_gateway import TASK_ROUTING

logger = logging.getLogger("task_router")

TIER_LIMITS: Dict[str, Dict[str, int]] = {
    "free": {"messages": 15, "tokens_per_msg": 200},
    "plus": {"messages": 50, "tokens_per_msg": 400},
    "premium": {"messages": 150, "tokens_per_msg": 600},
    "pro": {"messages": 500, "tokens_per_msg": 1000},
    "yearly": {"messages": 9999, "tokens_per_msg": 1200},
}

LEAN_FIRST = {"huggingface", "groq"}


def _ordered_models(tier: str, task: str) -> List[str]:
    entries = list(TASK_ROUTING.get(task, TASK_ROUTING["general"]))
    if tier in {"free", "plus"}:
        entries.sort(key=lambda entry: 0 if entry["provider"] in LEAN_FIRST else 1)
    return [f"{entry['provider']}/{entry['model']}" for entry in entries]


TASK_MODELS: Dict[str, Dict[str, List[str]]] = {
    tier: {task: _ordered_models(tier, task) for task in TASK_ROUTING}
    for tier in TIER_LIMITS
}


def get_best_model(tier: str, task: str = "general") -> str:
    models = _ordered_models(tier, task)
    return models[0]


def get_fallback_models(tier: str, task: str = "general") -> List[str]:
    return _ordered_models(tier, task)


def get_tier_limits(tier: str) -> Dict[str, int]:
    return dict(TIER_LIMITS.get(tier, TIER_LIMITS["free"]))


def estimate_cost(provider: str, tokens: int) -> float:
    if "internal" in provider:
        return 0.0
    rates = {
        "gemini": 0.0005,
        "groq": 0.0003,
        "openrouter": 0.0008,
        "huggingface": 0.0001,
    }
    provider_name = provider.split("/", 1)[0].lower()
    return max(0, int(tokens)) * rates.get(provider_name, 0.0003) / 1000


async def log_model_usage(
    user_id: str, provider: str, task: str, latency_ms: float,
    tokens_used: int = 0, success: bool = True,
) -> None:
    try:
        from app.infrastructure.database.supabase_client import get_db
        get_db().table("ai_metrics").insert({
            "user_id": user_id,
            "provider": provider,
            "task_type": task,
            "latency_ms": latency_ms,
            "tokens_used": max(0, int(tokens_used)),
            "success": bool(success),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
    except Exception as exc:
        logger.debug("AI metric write skipped (%s)", type(exc).__name__)


__all__ = [
    "TASK_MODELS", "TIER_LIMITS", "get_best_model", "get_fallback_models",
    "get_tier_limits", "estimate_cost", "log_model_usage",
]
