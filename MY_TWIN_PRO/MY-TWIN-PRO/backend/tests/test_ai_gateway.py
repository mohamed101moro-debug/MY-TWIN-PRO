"""Regression tests for the single AI provider gateway."""
import pytest

from app.infrastructure.ai.ai_gateway import AIGateway, APIKeyManager


def test_cache_key_uses_entire_prompt_and_execution_context():
    first = AIGateway._cache_key("user-a", "x" * 300 + "A", "general", "free")
    changed_tail = AIGateway._cache_key("user-a", "x" * 300 + "B", "general", "free")
    changed_task = AIGateway._cache_key("user-a", "x" * 301, "emotional", "free")
    changed_tier = AIGateway._cache_key("user-a", "x" * 301, "general", "premium")
    other_user = AIGateway._cache_key("user-b", "x" * 301, "general", "free")
    assert len({first, changed_tail, changed_task, changed_tier, other_user}) == 5


def test_api_key_manager_never_bypasses_quota_or_failure_limit():
    manager = APIKeyManager()
    manager._keys["groq"] = [{"key": "unit-test-secret", "usage": 0, "failures": 0}]
    manager._daily_limits["groq"] = 1

    assert manager.get_key("groq") == "unit-test-secret"
    assert manager.get_key("groq") is None

    manager._keys["groq"] = [{"key": "failed-secret", "usage": 0, "failures": 0}]
    for _ in range(3):
        manager.mark_failure("groq", "failed-secret")
    assert manager.get_key("groq") is None
    assert manager.is_available("groq") is False


def test_user_scoped_ai_cache_does_not_cross_user_boundaries():
    from app.infrastructure.cache.cache_service import cache_ai_response, get_ai_response

    cache_ai_response("user-a:prompt-digest", "private response for user A", ttl=60)
    assert get_ai_response("user-a:prompt-digest") == "private response for user A"
    assert get_ai_response("user-b:prompt-digest") is None


@pytest.mark.asyncio
async def test_route_many_runs_selected_models_and_preserves_result_order(monkeypatch):
    gateway = AIGateway()
    selected = [
        "groq/llama-3.3-70b-versatile",
        "gemini/gemini-2.5-flash",
    ]

    async def fake_execute(entry, prompt):
        return f"answer:{entry['provider']}", None, 12.5

    monkeypatch.setattr(gateway, "_execute_entry", fake_execute)
    results = await gateway.route_many(
        prompt="Explain continuity.",
        selected_models=selected,
        task="general",
        user_id="user-a",
        tier="premium",
    )

    assert [item["model_id"] for item in results] == selected
    assert [item["response"] for item in results] == ["answer:groq", "answer:gemini"]
    assert all(item["success"] for item in results)


@pytest.mark.asyncio
async def test_route_rejects_model_not_in_task_catalog():
    gateway = AIGateway()
    with pytest.raises(ValueError, match="selected_model_not_allowed_for_task"):
        await gateway.route(
            prompt="hello",
            task="general",
            user_id="user-a",
            tier="free",
            selected_model="groq/not-a-real-allowlisted-model",
        )


@pytest.mark.asyncio
async def test_ai_gateway_general_falls_back_without_configured_keys():
    gateway = AIGateway()
    gateway.key_manager._keys = {provider: [] for provider in gateway.key_manager._keys}
    text, provider = await gateway.route(prompt="What is a digital entity?", task="general")
    assert isinstance(text, str) and len(text) > 5
    assert provider == "local" or provider == "fallback"


def test_conversation_response_cache_is_isolated_by_user():
    from app.infrastructure.cache.cache_service import set_cached_response, get_cached_response

    set_cached_response(
        "private message",
        "MyTwin",
        "ar",
        "private answer A",
        ttl=60,
        user_id="cache-user-a",
    )
    assert get_cached_response(
        "private message", "MyTwin", "ar", user_id="cache-user-a"
    ) == "private answer A"
    assert get_cached_response(
        "private message", "MyTwin", "ar", user_id="cache-user-b"
    ) is None
    assert get_cached_response("private message", "MyTwin", "ar") is None
