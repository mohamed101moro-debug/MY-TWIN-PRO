"""Contract tests for the authenticated Twin Eye AI Connector API."""
import pytest
from fastapi import HTTPException

from app.api.routes import twin_eye_ai
from app.api.routes.twin_eye_ai import AIExecuteRequest


@pytest.mark.asyncio
async def test_single_execution_passes_user_tier_and_selected_model(monkeypatch):
    async def allow_request(user_id, tier):
        return True, 99
    monkeypatch.setattr(twin_eye_ai, "check_message_limit", allow_request)
    async def fake_route(**kwargs):
        assert kwargs["user_id"] == "user-123"
        assert kwargs["tier"] == "premium"
        assert kwargs["selected_model"] == "gemini/gemini-2.5-flash"
        return "response", "gemini"

    monkeypatch.setattr(twin_eye_ai.ai_gateway, "route", fake_route)
    result = await twin_eye_ai.execute_ai(
        AIExecuteRequest(
            prompt="Summarize this task.",
            task="general",
            mode="single",
            selected_models=["gemini/gemini-2.5-flash"],
            use_mytwin_context=False,
        ),
        user_id="user-123",
        tier="premium",
    )
    assert result["mode"] == "single"
    assert result["provider"] == "gemini"
    assert result["response"] == "response"


@pytest.mark.asyncio
async def test_parallel_execution_returns_separate_model_results(monkeypatch):
    async def allow_request(user_id, tier):
        return True, 99
    monkeypatch.setattr(twin_eye_ai, "check_message_limit", allow_request)
    async def fake_route_many(**kwargs):
        assert kwargs["user_id"] == "user-456"
        assert kwargs["tier"] == "plus"
        return [
            {"model_id": "groq/model-a", "success": True, "response": "A"},
            {"model_id": "gemini/model-b", "success": True, "response": "B"},
        ]

    monkeypatch.setattr(twin_eye_ai.ai_gateway, "route_many", fake_route_many)
    result = await twin_eye_ai.execute_ai(
        AIExecuteRequest(
            prompt="Compare two independent answers.",
            task="general",
            mode="parallel",
            selected_models=["groq/llama-3.3-70b-versatile", "gemini/gemini-2.5-flash"],
            use_mytwin_context=False,
        ),
        user_id="user-456",
        tier="plus",
    )
    assert result["mode"] == "parallel"
    assert [item["response"] for item in result["results"]] == ["A", "B"]


@pytest.mark.asyncio
async def test_parallel_mode_requires_two_models():
    with pytest.raises(HTTPException) as error:
        await twin_eye_ai.execute_ai(
            AIExecuteRequest(
                prompt="Compare.",
                task="general",
                mode="parallel",
                selected_models=["groq/llama-3.3-70b-versatile"],
            ),
            user_id="user-789",
            tier="free",
        )
    assert error.value.status_code == 422


@pytest.mark.asyncio
async def test_catalog_exposes_availability_without_provider_secrets(monkeypatch):
    monkeypatch.setattr(
        twin_eye_ai.ai_gateway,
        "catalog",
        lambda task: [{
            "id": "groq/llama-3.3-70b-versatile",
            "provider": "groq",
            "model": "llama-3.3-70b-versatile",
            "available": True,
            "default_order": 1,
        }],
    )
    result = await twin_eye_ai.get_ai_catalog(task="general", user_id="user-abc", tier="free")
    assert result["models"][0]["available"] is True
    assert "key" not in result["models"][0]


@pytest.mark.asyncio
async def test_daily_message_limit_blocks_connector_execution(monkeypatch):
    async def deny_request(user_id, tier):
        return False, 0

    async def should_not_execute(**kwargs):
        raise AssertionError("gateway must not run after quota denial")

    monkeypatch.setattr(twin_eye_ai, "check_message_limit", deny_request)
    monkeypatch.setattr(twin_eye_ai.ai_gateway, "route", should_not_execute)
    with pytest.raises(HTTPException) as error:
        await twin_eye_ai.execute_ai(
            AIExecuteRequest(prompt="Blocked request.", task="general", mode="single"),
            user_id="user-over-limit",
            tier="free",
        )
    assert error.value.status_code == 429


@pytest.mark.asyncio
async def test_single_execution_attaches_existing_mytwin_context(monkeypatch):
    async def allow_request(user_id, tier):
        return True, 99

    async def fake_context(**kwargs):
        assert kwargs["user_id"] == "user-context"
        assert kwargs["query"] == "Continue my project"
        return {
            "source": "mytwin",
            "identity": {"twin_name": "MyTwin"},
            "memories": [{"content": "The user is building Twin Eye."}],
        }

    async def fake_route(**kwargs):
        assert "MYTWIN_REFERENCE_CONTEXT_JSON" in kwargs["prompt"]
        assert "The user is building Twin Eye." in kwargs["prompt"]
        return "context-aware response", "gemini"

    monkeypatch.setattr(twin_eye_ai, "check_message_limit", allow_request)
    monkeypatch.setattr(twin_eye_ai.mytwin_context_bridge, "get_context", fake_context)
    monkeypatch.setattr(twin_eye_ai.ai_gateway, "route", fake_route)

    result = await twin_eye_ai.execute_ai(
        AIExecuteRequest(prompt="Continue my project", task="general"),
        user_id="user-context",
        tier="premium",
    )

    assert result["context"] == {"source": "mytwin", "attached": True}
    assert result["response"] == "context-aware response"


@pytest.mark.asyncio
async def test_context_endpoint_uses_authenticated_owner_and_existing_memory(monkeypatch):
    async def fake_context(**kwargs):
        assert kwargs == {
            "user_id": "owner-1",
            "query": "my goals",
            "lang": "ar",
            "memory_limit": 5,
        }
        return {"source": "mytwin", "memories": [{"content": "goal"}]}

    monkeypatch.setattr(twin_eye_ai.mytwin_context_bridge, "get_context", fake_context)
    result = await twin_eye_ai.get_mytwin_context(
        query="my goals", lang="ar", user_id="owner-1",
    )
    assert result["source"] == "mytwin"
    assert result["memories"][0]["content"] == "goal"


@pytest.mark.asyncio
async def test_memory_event_requires_explicit_remember_true():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        twin_eye_ai.TwinEyeMemoryEvent(
            event_type="task_completed",
            summary="Completed a user-approved task.",
        )


@pytest.mark.asyncio
async def test_memory_event_is_written_to_mytwin_memory(monkeypatch):
    async def fake_remember_event(**kwargs):
        assert kwargs["user_id"] == "owner-2"
        assert kwargs["event_type"] == "task_completed"
        assert kwargs["summary"] == "Completed task"
        return "memory-123"

    monkeypatch.setattr(twin_eye_ai.mytwin_context_bridge, "remember_event", fake_remember_event)
    request = twin_eye_ai.TwinEyeMemoryEvent(
        event_type="task_completed",
        summary="Completed task",
        remember=True,
    )
    result = await twin_eye_ai.remember_twin_eye_event(request, user_id="owner-2")
    assert result == {
        "status": "remembered",
        "memory_id": "memory-123",
        "memory_owner": "mytwin",
    }
