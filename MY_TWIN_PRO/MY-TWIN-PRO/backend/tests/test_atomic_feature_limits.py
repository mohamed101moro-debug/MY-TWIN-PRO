import pytest

from app.domain.services import limits_service


class FakeRPC:
    def __init__(self, value):
        self.value = value

    def execute(self):
        return type("Result", (), {"data": self.value})()


class FakeDB:
    def __init__(self, value):
        self.value = value
        self.calls = []

    def rpc(self, name, args):
        self.calls.append((name, args))
        return FakeRPC(self.value)


@pytest.mark.asyncio
async def test_feature_limit_consumption_uses_atomic_rpc(monkeypatch):
    db = FakeDB(2)
    monkeypatch.setattr(limits_service, "get_db", lambda: db)

    allowed, remaining = await limits_service.check_feature_usage("user-a", "plus", "dreams")

    assert allowed is True
    assert remaining == 1
    assert db.calls == [(
        "consume_daily_feature",
        {"p_user_id": "user-a", "p_feature": "dreams", "p_limit": 3},
    )]


@pytest.mark.asyncio
async def test_feature_limit_denial_does_not_allow_on_rpc_exhaustion(monkeypatch):
    db = FakeDB(-1)
    monkeypatch.setattr(limits_service, "get_db", lambda: db)

    allowed, remaining = await limits_service.check_feature_usage("user-a", "premium", "vision")

    assert allowed is False
    assert remaining == 0


@pytest.mark.asyncio
async def test_feature_not_included_in_tier_is_denied_without_rpc(monkeypatch):
    db = FakeDB(1)
    monkeypatch.setattr(limits_service, "get_db", lambda: db)

    allowed, remaining = await limits_service.check_feature_usage("user-a", "free", "vision")

    assert allowed is False
    assert remaining == 0
    assert db.calls == []
