"""Legacy compatibility import for the canonical task routing service."""
from app.domain.services.task_router import (
    TASK_MODELS,
    TIER_LIMITS,
    estimate_cost,
    get_best_model,
    get_fallback_models,
    get_tier_limits,
    log_model_usage,
)

__all__ = [
    "TASK_MODELS", "TIER_LIMITS", "estimate_cost", "get_best_model",
    "get_fallback_models", "get_tier_limits", "log_model_usage",
]
