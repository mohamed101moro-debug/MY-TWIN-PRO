"""Regression tests: cache hits must never suppress side-effecting tool calls."""
from unittest.mock import AsyncMock

import pytest

from app.features.tools import tool_executor as executor_module
from app.features.tools.capability_registry import CapabilityRegistry
from app.features.tools.tool_registry import ToolRegistry


@pytest.fixture(autouse=True)
def clear_tool_cache():
    executor_module._cache.clear()
    yield
    executor_module._cache.clear()


def install_fake_tool(monkeypatch, metadata, function):
    monkeypatch.setattr(CapabilityRegistry, "get", lambda _name: None)
    monkeypatch.setattr(CapabilityRegistry, "get_metadata", lambda _name: {})
    monkeypatch.setattr(CapabilityRegistry, "update_health", lambda *_args: None)
    monkeypatch.setattr(ToolRegistry, "get_tool", lambda _name: function)
    monkeypatch.setattr(ToolRegistry, "get_metadata", lambda _name: metadata, raising=False)


@pytest.mark.asyncio
async def test_side_effecting_tool_is_executed_for_each_identical_request(monkeypatch):
    calls = 0

    async def side_effect(_user_id, _message):
        nonlocal calls
        calls += 1
        return {"operation": calls}

    install_fake_tool(monkeypatch, {"side_effects": True}, side_effect)
    executor = executor_module.ToolExecutor()
    executor._save_to_history = AsyncMock()

    first = await executor._execute_registered("payment", "same request", "user-a", "pro")
    second = await executor._execute_registered("payment", "same request", "user-a", "pro")

    assert first == {"operation": 1}
    assert second == {"operation": 2}
    assert calls == 2
    assert executor_module._cache == {}


@pytest.mark.asyncio
async def test_read_only_tool_can_reuse_cached_result(monkeypatch):
    calls = 0

    async def read_only(_user_id, _message):
        nonlocal calls
        calls += 1
        return {"snapshot": "stable"}

    install_fake_tool(monkeypatch, {"side_effects": False}, read_only)
    executor = executor_module.ToolExecutor()
    executor._save_to_history = AsyncMock()

    first = await executor._execute_registered("profile_read", "same request", "user-a", "pro")
    second = await executor._execute_registered("profile_read", "same request", "user-a", "pro")

    assert first == second == {"snapshot": "stable"}
    assert calls == 1


@pytest.mark.asyncio
async def test_missing_side_effect_metadata_defaults_to_non_cacheable(monkeypatch):
    calls = 0

    async def unclassified(_user_id, _message):
        nonlocal calls
        calls += 1
        return calls

    install_fake_tool(monkeypatch, {}, unclassified)
    executor = executor_module.ToolExecutor()
    executor._save_to_history = AsyncMock()

    await executor._execute_registered("unclassified", "same request", "user-a", "pro")
    await executor._execute_registered("unclassified", "same request", "user-a", "pro")

    assert calls == 2
    assert executor_module._cache == {}


def test_cache_is_bounded(monkeypatch):
    monkeypatch.setattr(executor_module, "MAX_CACHE_ENTRIES", 2)

    executor_module._cache_set("one", 1)
    executor_module._cache_set("two", 2)
    executor_module._cache_set("three", 3)

    assert len(executor_module._cache) == 2
    assert "one" not in executor_module._cache
    assert executor_module._cache["three"]["result"] == 3
