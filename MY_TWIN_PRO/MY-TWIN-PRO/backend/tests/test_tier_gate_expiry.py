import pytest

from app.features.economy import tier_gate
from app.domain.billing import subscription_service


@pytest.mark.asyncio
async def test_expired_subscription_is_gated_as_free(monkeypatch):
    tier_gate._CACHE.clear()

    async def expired_subscription(_user_id):
        return {
            "tier": "free",
            "stored_tier": "premium",
            "is_active": False,
            "expires_at": "2020-01-01T00:00:00+00:00",
        }

    monkeypatch.setattr(subscription_service, "get_user_subscription", expired_subscription)
    gating = await tier_gate.get_gating("expired-user")

    assert gating["_tier"] == "free"
    assert gating["dreams_enabled"] is False
    assert gating["vision_enabled"] is False


@pytest.mark.asyncio
async def test_active_plus_subscription_receives_only_plus_feature_flags(monkeypatch):
    tier_gate._CACHE.clear()

    async def active_plus(_user_id):
        return {
            "tier": "plus",
            "stored_tier": "plus",
            "is_active": True,
            "expires_at": "2099-01-01T00:00:00+00:00",
        }

    monkeypatch.setattr(subscription_service, "get_user_subscription", active_plus)
    gating = await tier_gate.get_gating("plus-user")

    assert gating["_tier"] == "plus"
    assert gating["dreams_enabled"] is True
    assert gating["coaching_enabled"] is True
    assert gating["vision_enabled"] is False
    assert gating["proactive_enabled"] is False
