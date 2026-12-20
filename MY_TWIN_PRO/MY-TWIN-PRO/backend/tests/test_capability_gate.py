import pytest
from types import SimpleNamespace

from app.core.capability_gate import can_use_capability


class FakeQuery:
    def __init__(self, data):
        self.data = data

    def select(self, *_args):
        return self

    def eq(self, *_args):
        return self

    def gt(self, *_args):
        return self

    def maybe_single(self):
        return self

    def execute(self):
        return SimpleNamespace(data=self.data)


class FakeDatabase:
    def table(self, name):
        if name == "capability_passes":
            return FakeQuery([])
        if name == "twin_internal_states":
            return FakeQuery({"energy_level": 0.5})
        raise AssertionError(f"Unexpected table access: {name}")


@pytest.mark.asyncio
async def test_capability_gate_uses_effective_server_tier_not_profile_cache(monkeypatch):
    from app.core import capability_gate

    monkeypatch.setattr(capability_gate, "get_db", lambda: FakeDatabase())
    # A stale cached/profile Pro tier must not elevate the server-resolved Free tier.
    result = await can_use_capability("user-1", "free", "code_lab")
    assert result == {"allowed": False, "reason": "tier_locked"}


@pytest.mark.asyncio
async def test_capability_gate_allows_authorized_tier_with_sufficient_energy(monkeypatch):
    from app.core import capability_gate

    monkeypatch.setattr(capability_gate, "get_db", lambda: FakeDatabase())
    result = await can_use_capability("user-1", "premium", "code_lab")
    assert result == {"allowed": True, "reason": "energy_ok"}


@pytest.mark.asyncio
async def test_capability_gate_fails_closed_when_database_is_unavailable(monkeypatch):
    from app.core import capability_gate

    def unavailable():
        raise RuntimeError("database offline")

    monkeypatch.setattr(capability_gate, "get_db", unavailable)
    result = await can_use_capability("user-1", "premium", "code_lab")
    assert result == {"allowed": False, "reason": "service_unavailable"}


@pytest.mark.asyncio
async def test_chat_does_not_execute_denied_specialist_capability(monkeypatch):
    from app.api.routes import chat as chat_routes
    from app.core import capability_gate

    async def deny(_user_id, _tier, _capability):
        return {"allowed": False, "reason": "tier_locked"}

    monkeypatch.setattr(capability_gate, "can_use_capability", deny)
    response = await chat_routes.chat(
        chat_routes.ChatRequest(message="write a production application", requested_capability="code_lab"),
        user_id="user-1",
        tier="free",
    )

    assert response["capability_denied"] is True
    assert response["capability_reason"] == "tier_locked"
    assert "غير متاحة" in response["reply"]


def test_chat_request_rejects_unknown_capability_names():
    from pydantic import ValidationError
    from app.api.routes.chat import ChatRequest

    with pytest.raises(ValidationError):
        ChatRequest(message="test", requested_capability="admin_root")
