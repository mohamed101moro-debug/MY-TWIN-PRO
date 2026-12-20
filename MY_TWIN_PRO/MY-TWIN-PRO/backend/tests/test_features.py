"""Deterministic feature-orchestrator contract tests with injected dependencies."""
from unittest.mock import AsyncMock, Mock

import pytest


class FakeGateway:
    async def route(self, *_args, **_kwargs):
        return "A deterministic test response.", "test"


class FakeMemory:
    async def get_entity(self, *_args, **_kwargs):
        return {}

    async def get_entity_list(self, *_args, **_kwargs):
        return []

    async def store_entity(self, *_args, **_kwargs):
        return "test-memory-id"

    async def store_engine_output(self, *_args, **_kwargs):
        return "test-engine-output-id"

    async def get_engine_outputs(self, *_args, **_kwargs):
        return []


@pytest.mark.asyncio
async def test_study_session_uses_initialized_plugin_dependencies(monkeypatch):
    from app.features.study.athena_orchestrator import ATHENAOrchestrator

    plugin = ATHENAOrchestrator()
    assert await plugin.initialize(FakeGateway(), FakeMemory()) is True
    monkeypatch.setattr(plugin, "_get_emotion", AsyncMock(return_value="neutral"))
    monkeypatch.setattr(plugin.personality, "get_greeting", AsyncMock(return_value="مرحباً"))
    monkeypatch.setattr(plugin, "_generate_explanation", AsyncMock(return_value={"simplified": "شرح اختباري"}))

    try:
        result = await plugin.start_study_session("test-user", "الذكاء الاصطناعي", "teen", "ar")
        assert result["concept"] == "الذكاء الاصطناعي"
        assert result["explanation"]["simplified"] == "شرح اختباري"
        assert result["next_step"] == "ask_understanding"
    finally:
        await plugin.shutdown()


@pytest.mark.asyncio
async def test_dream_interpretation_uses_initialized_gateway_and_memory(monkeypatch):
    from app.features.dreams.dream_orchestrator import DreamOrchestrator

    plugin = DreamOrchestrator()
    assert await plugin.initialize(FakeGateway(), FakeMemory()) is True
    monkeypatch.setattr(plugin.context, "build_context", AsyncMock(return_value={"previous_dreams_count": 0, "recurring_symbols": []}))
    monkeypatch.setattr(plugin.bridge, "store_dream", AsyncMock(return_value="stored"))

    try:
        result = await plugin.interpret("test-user", "حلمت أنني أطير", "ar")
        assert result["status"] == "success"
        assert result["data"]["school_used"] == "all"
    finally:
        await plugin.shutdown()


@pytest.mark.asyncio
async def test_life_coach_exposes_current_goal_assessment_contract():
    from app.features.life_coach.life_coach_orchestrator import LifeCoachOrchestrator

    plugin = LifeCoachOrchestrator()
    result = await plugin.assess_goal("test-user", "أتعلم البرمجة خلال شهر", "ar")
    assert result["original_goal"] == "أتعلم البرمجة خلال شهر"
    assert "smart_assessment" in result
    assert "realistic_score" in result


@pytest.mark.asyncio
async def test_smart_home_command_uses_sync_action_log_and_async_state_storage(monkeypatch):
    from app.features.smart_home.smart_home_orchestrator import SmartHomeOrchestrator
    import app.memory.emotional.emotional_memory as emotional_memory

    plugin = SmartHomeOrchestrator()
    fake_memory = FakeMemory()
    assert await plugin.initialize(FakeGateway(), fake_memory) is True
    assert plugin.automation.memory_client is fake_memory
    environment = {
        "rooms": {"living_room": {"devices": [], "lighting": "off", "occupancy": False}},
        "outdoor": {"weather": {}, "hour": 12},
        "people": [],
    }
    monkeypatch.setattr(plugin.environment, "build_world_model", AsyncMock(return_value=environment))
    monkeypatch.setattr(plugin.decision, "decide", AsyncMock(return_value={"decisions": [], "should_act": False, "should_ask": False}))
    monkeypatch.setattr(plugin.predictive, "predict", AsyncMock(return_value={}))
    proposal_log = AsyncMock()
    monkeypatch.setattr(plugin.automation, "log_proposal", proposal_log)
    save_state = AsyncMock()
    monkeypatch.setattr(plugin.memory, "save_state", save_state)
    monkeypatch.setattr(plugin, "_save_to_history", AsyncMock())
    monkeypatch.setattr(emotional_memory, "get_emotional_state_for_response", AsyncMock(return_value={"current_emotion": "neutral"}))
    import app.twin_brain.identity_service as identity_service
    monkeypatch.setattr(identity_service, "get_identity_context", AsyncMock(return_value={
        "twin_name": "MyTwin", "personality": "supportive", "traits": [],
        "evolution_stage": 1, "bond_level": 0, "phase": "stranger",
    }))

    try:
        result = await plugin.process_command("test-user", "شغل النور", "ar")
        assert result["command"] == "شغل النور"
        assert result["executed"] is False
        proposal_log.assert_awaited_once_with("test-user", {"command": "شغل النور", "environment": environment})
        save_state.assert_awaited_once_with("test-user", environment)
    finally:
        await plugin.shutdown()
