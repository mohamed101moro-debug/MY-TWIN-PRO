import pytest

from app.api.dependencies import capabilities


@pytest.mark.asyncio
async def test_feature_gate_uses_authenticated_user_and_requested_server_flag(monkeypatch):
    calls = []
    monkeypatch.setattr(capabilities, "get_db", lambda: "service-db")

    async def fake_assert_feature(user_id, db, flag):
        calls.append((user_id, db, flag))

    monkeypatch.setattr(capabilities, "assert_feature", fake_assert_feature)
    dependency = capabilities.require_feature_flag("vision_enabled")

    result = await dependency(user_id="user-a")

    assert result == "user-a"
    assert calls == [("user-a", "service-db", "vision_enabled")]


@pytest.mark.asyncio
async def test_daily_feature_gate_enforces_capability_tier_before_quota(monkeypatch):
    from app.core import capability_gate
    from fastapi import HTTPException

    async def deny(_user_id, _tier, _capability):
        return {"allowed": False, "reason": "tier_locked"}

    monkeypatch.setattr(capability_gate, "can_use_capability", deny)
    dependency = capabilities.require_daily_feature("business")

    with pytest.raises(HTTPException) as error:
        await dependency(user_id="free-user", tier="free")

    assert error.value.status_code == 402
    assert error.value.detail["capability"] == "business"


@pytest.mark.asyncio
async def test_daily_feature_gate_checks_quota_after_capability_authorization(monkeypatch):
    from app.core import capability_gate

    async def allow(_user_id, _tier, _capability):
        return {"allowed": True, "reason": "energy_ok"}

    calls = []
    async def consume(user_id, tier, feature):
        calls.append((user_id, tier, feature))
        return True, 4

    monkeypatch.setattr(capability_gate, "can_use_capability", allow)
    monkeypatch.setattr(capabilities, "check_feature_usage", consume)
    dependency = capabilities.require_daily_feature("business")

    result = await dependency(user_id="plus-user", tier="plus")

    assert result == "plus-user"
    assert calls == [("plus-user", "plus", "business")]
