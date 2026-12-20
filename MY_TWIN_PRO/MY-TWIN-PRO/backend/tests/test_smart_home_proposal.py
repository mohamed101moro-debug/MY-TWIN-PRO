import pytest
from unittest.mock import AsyncMock, Mock

from app.features.smart_home.smart_home_orchestrator import SmartHomeOrchestrator


@pytest.mark.asyncio
async def test_smart_home_command_is_never_reported_as_executed_without_device_gateway(monkeypatch):
    orchestrator = SmartHomeOrchestrator()
    monkeypatch.setattr(orchestrator, "_inject_dependencies", AsyncMock())
    monkeypatch.setattr(orchestrator.environment, "build_world_model", AsyncMock(return_value={"temperature": 24}))
    monkeypatch.setattr(orchestrator.decision, "decide", AsyncMock(return_value={"should_act": True, "action": "turn_on_light"}))
    monkeypatch.setattr(orchestrator.predictive, "predict", AsyncMock(return_value={"forecast": "stable"}))
    monkeypatch.setattr(orchestrator.personality, "get_environment_for_emotion", Mock(return_value={"tone": "calm"}))
    log_proposal = AsyncMock()
    monkeypatch.setattr(orchestrator.automation, "log_proposal", log_proposal)
    monkeypatch.setattr(orchestrator.memory, "save_state", AsyncMock())
    monkeypatch.setattr(orchestrator, "_save_to_history", AsyncMock())
    import app.twin_brain.identity_service as identity_service
    monkeypatch.setattr(identity_service, "get_identity_context", AsyncMock(return_value={
        "twin_name": "MyTwin", "personality": "supportive", "traits": [],
        "evolution_stage": 1, "bond_level": 0, "phase": "stranger",
    }))

    result = await orchestrator.process_command("user-1", "turn on the lights", "en")

    assert result["proposed_action"] is True
    assert result["execution_status"] == "proposal_only"
    assert result["executed"] is False
    assert result["requires_device_gateway"] is True
    log_proposal.assert_awaited_once_with("user-1", {"command": "turn on the lights", "environment": {"temperature": 24}})
