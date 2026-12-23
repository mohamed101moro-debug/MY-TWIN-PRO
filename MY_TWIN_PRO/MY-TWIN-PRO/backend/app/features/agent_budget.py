"""Bounded tool budget with real subscription feature checks."""
import logging
from typing import Dict

logger = logging.getLogger("agent_budget")

FEATURE_BY_TOOL = {
    "study": "study",
    "business": "business",
    "code": "code_lab",
    "life_coach": "life_coach",
    "dream": "dreams",
}


class AgentBudget:
    def __init__(self):
        self.default_limits = {"max_tool_calls": 5, "max_cost": 0.05, "max_time_ms": 20000}
        self.tool_costs = {
            "emotional_state": 0.001, "user_identity": 0.001,
            "reflections": 0.001, "people_network": 0.001,
            "study": 0.005, "business": 0.005, "code": 0.008,
            "life_coach": 0.005, "dream": 0.003, "recommendation": 0.001,
        }

    def get_limits(self, tier: str = "free") -> Dict:
        limits = self.default_limits.copy()
        if tier in {"premium", "pro", "yearly"}:
            limits.update(max_tool_calls=10, max_cost=0.10, max_time_ms=30000)
        elif tier == "plus":
            limits.update(max_tool_calls=7, max_cost=0.07, max_time_ms=25000)
        return limits

    async def can_execute(
        self, tool_name: str, calls_made: int, cost_so_far: float,
        time_elapsed_ms: float, user_id: str, tier: str = "free",
    ) -> bool:
        limits = self.get_limits(tier)
        if calls_made >= limits["max_tool_calls"]:
            return False
        if cost_so_far + self.tool_costs.get(tool_name, 0.001) > limits["max_cost"]:
            return False
        if time_elapsed_ms > limits["max_time_ms"]:
            return False

        feature = FEATURE_BY_TOOL.get(tool_name)
        if not feature:
            return True
        try:
            from app.domain.services.tier_service import get_tier_features
            features = get_tier_features(tier)
            if tool_name == "life_coach" and not features.get("coaching", False):
                return False
            if tool_name == "dream" and not features.get("dreams", False):
                return False
            if feature in {"business", "code_lab", "study"} and not features.get(feature, False):
                return False
            from app.domain.services.limits_service import check_feature_usage
            allowed, _remaining = await check_feature_usage(user_id, tier, feature)
            return bool(allowed)
        except Exception as exc:
            logger.warning("Feature quota check failed closed for %s (%s)", tool_name, type(exc).__name__)
            return False

    def get_tool_cost(self, tool_name: str) -> float:
        return self.tool_costs.get(tool_name, 0.001)


agent_budget = AgentBudget()
