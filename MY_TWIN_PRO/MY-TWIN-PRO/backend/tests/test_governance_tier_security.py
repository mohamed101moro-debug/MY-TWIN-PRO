import pytest

from app.core.security import extract_tier
from app.middleware.governance import _live_tier


def test_extract_tier_never_reads_user_editable_metadata():
    assert extract_tier({"user_metadata": {"tier": "pro"}}) == "free"
    assert extract_tier({"tier": "pro"}) == "free"


def test_extract_tier_accepts_only_server_managed_app_metadata():
    assert extract_tier({"app_metadata": {"tier": "premium"}}) == "premium"
    assert extract_tier({"app_metadata": {"tier": 99}}) == "free"


@pytest.mark.asyncio
async def test_governance_uses_effective_subscription_not_jwt_claim(monkeypatch):
    from app.api.dependencies import auth

    async def premium_from_database(user_id):
        assert user_id == "user-1"
        return "premium"

    monkeypatch.setattr(auth, "get_user_tier", premium_from_database)

    assert await _live_tier(
        "user-1",
        {"user_metadata": {"tier": "free"}, "app_metadata": {"tier": "free"}},
    ) == "premium"


@pytest.mark.asyncio
async def test_governance_fails_closed_when_entitlement_lookup_fails(monkeypatch):
    from app.api.dependencies import auth

    async def unavailable(user_id):
        raise RuntimeError("subscription database unavailable")

    monkeypatch.setattr(auth, "get_user_tier", unavailable)

    assert await _live_tier(
        "user-1",
        {"user_metadata": {"tier": "pro"}, "app_metadata": {"tier": "pro"}},
    ) == "free"


@pytest.mark.asyncio
async def test_governance_fails_closed_without_authenticated_identity():
    assert await _live_tier(None, {"user_metadata": {"tier": "pro"}}) == "free"
