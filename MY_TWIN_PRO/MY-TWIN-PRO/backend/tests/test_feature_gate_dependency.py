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
