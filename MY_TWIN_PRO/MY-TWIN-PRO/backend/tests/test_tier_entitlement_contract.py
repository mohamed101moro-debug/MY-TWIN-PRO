from app.api.routes.economy_routes import PRICING
from app.domain.services.tier_service import TIER_CONFIGS


def test_public_catalog_matches_server_limits_and_feature_flags():
    for plan in PRICING:
        tier = plan["tier"]
        config = TIER_CONFIGS[tier]
        gating = plan["gating"]

        assert plan["price"] == config["price"], tier
        assert gating["messages_per_day"] == config["daily_messages"], tier
        assert gating["memory_days"] == config["memory_days"], tier
        assert gating["dreams_enabled"] is config["dreams_feature"], tier
        assert gating["coaching_enabled"] is config["coaching"], tier
