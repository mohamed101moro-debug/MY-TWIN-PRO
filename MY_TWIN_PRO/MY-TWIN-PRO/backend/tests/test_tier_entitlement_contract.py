from app.api.routes.economy_routes import PRICING
from app.domain.services.tier_service import TIER_CONFIGS
from app.domain.billing.subscription_service import SUBSCRIPTION_PLANS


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
        assert gating["vision_enabled"] is (config["daily_features"]["vision"] > 0), tier
        assert gating["proactive_enabled"] is (config["daily_features"]["proactive"] > 0), tier
        assert gating["priority_inference"] is config["priority_inference"], tier


def test_billing_status_catalog_matches_public_tier_catalog():
    for plan in PRICING:
        tier = plan["tier"]
        billing_plan = SUBSCRIPTION_PLANS[tier]
        assert billing_plan["price"] == plan["price"], tier
        assert billing_plan["messages"] == plan["gating"]["messages_per_day"], tier
