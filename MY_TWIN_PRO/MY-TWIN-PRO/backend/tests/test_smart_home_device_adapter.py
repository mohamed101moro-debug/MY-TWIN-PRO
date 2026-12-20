import pytest
from unittest.mock import AsyncMock

from app.features.smart_home import device_controllers as ha
from app.features.tools import tool_registry
from app.features.tools.execution_policy import execution_policy
from app.features.tools.execution_gateway import ExecutionGateway
from app.features.tools.approval_service import approval_service


def test_home_assistant_owner_binding_is_fail_closed(monkeypatch):
    monkeypatch.setattr(ha, "HOME_ASSISTANT_OWNER_USER_ID", "owner-a")
    assert ha.is_home_assistant_owner("owner-a") is True
    assert ha.is_home_assistant_owner("owner-b") is False
    monkeypatch.setattr(ha, "HOME_ASSISTANT_OWNER_USER_ID", "")
    assert ha.is_home_assistant_owner("owner-a") is False


def test_home_assistant_service_payload_validation():
    assert ha._validate_service_payload("climate.set_temperature", {"temperature": 22}) is True
    assert ha._validate_service_payload("climate.set_temperature", {"temperature": 60}) is False
    assert ha._validate_service_payload("light.turn_on", {"brightness": 500}) is False
    assert ha._validate_service_payload("light.turn_on", {"entity_id": "light.other"}) is False
    assert ha._validate_service_payload("switch.turn_on", {}) is True


@pytest.mark.asyncio
async def test_device_control_is_approval_gated(monkeypatch):
    metadata = tool_registry.ToolRegistry.get_metadata("device_control")
    decision = execution_policy.evaluate("device_control", metadata, "free")
    assert decision["decision"] == "require_approval"

    monkeypatch.setattr(
        approval_service,
        "create",
        AsyncMock(return_value={
            "id": "approval-device-1",
            "summary": "approved device action",
            "expires_at": "2030-01-01T00:00:00+00:00",
        }),
    )
    executor = AsyncMock(return_value={"status": "verified"})
    result = await ExecutionGateway().execute(
        "device_control",
        '{"entity_id":"light.office","service":"light.turn_on","data":{}}',
        "owner-a",
        "free",
        executor,
    )
    assert result["status"] == "approval_required"
    executor.assert_not_awaited()


@pytest.mark.asyncio
async def test_device_control_requires_owner_and_verified_state(monkeypatch):
    calls = {"service": 0, "memory": 0}
    monkeypatch.setattr(ha, "is_home_assistant_owner", lambda _user: True)

    async def devices(_user):
        return [{"entity_id": "light.office"}]

    states = iter([
        {"entity_id": "light.office", "state": "off", "attributes": {}},
        {"entity_id": "light.office", "state": "on", "attributes": {}},
    ])

    async def state(_user, _entity):
        return next(states)

    async def call_service(_user, _service, _entity, _data):
        calls["service"] += 1
        return True

    async def log_action(*_args, **_kwargs):
        calls["memory"] += 1

    monkeypatch.setattr(ha, "discover_devices", devices)
    monkeypatch.setattr(ha, "ha_get_state", state)
    monkeypatch.setattr(ha, "ha_call_service", call_service)
    from app.features.smart_home import automation_learning as automation_module
    monkeypatch.setattr(automation_module.automation_learning, "memory_client", object())
    monkeypatch.setattr(automation_module.automation_learning, "log_action", log_action)

    result = await tool_registry.tool_device_control(
        "owner-a",
        '{"entity_id":"light.office","service":"light.turn_on","data":{}}',
    )
    assert result["status"] == "verified"
    assert result["state"] == "on"
    assert calls == {"service": 1, "memory": 1}


@pytest.mark.asyncio
async def test_device_control_rejects_unverified_device_state(monkeypatch):
    monkeypatch.setattr(ha, "is_home_assistant_owner", lambda _user: True)
    from app.features.smart_home import automation_learning as automation_module
    monkeypatch.setattr(automation_module.automation_learning, "memory_client", object())
    monkeypatch.setattr(ha, "discover_devices", AsyncMock(return_value=[{"entity_id": "switch.pump"}]))
    monkeypatch.setattr(ha, "ha_get_state", AsyncMock(side_effect=[
        {"entity_id": "switch.pump", "state": "off", "attributes": {}},
        {"entity_id": "switch.pump", "state": "off", "attributes": {}},
        {"entity_id": "switch.pump", "state": "off", "attributes": {}},
        {"entity_id": "switch.pump", "state": "off", "attributes": {}},
    ]))
    monkeypatch.setattr(ha, "ha_call_service", AsyncMock(return_value=True))

    with pytest.raises(RuntimeError, match="device_state_not_verified"):
        await tool_registry.tool_device_control(
            "owner-a",
            '{"entity_id":"switch.pump","service":"switch.turn_on","data":{}}',
        )


@pytest.mark.asyncio
async def test_smart_home_learning_uses_only_confirmed_tcma_actions():
    from app.features.smart_home.automation_learning import AutomationLearning
    import json

    class Memory:
        def __init__(self):
            self.rows = {}
        async def store_engine_output(self, user_id, namespace, content):
            self.rows.setdefault((user_id, namespace), []).append({"content": content})
        async def get_engine_outputs(self, user_id, namespace, limit=100):
            return self.rows.get((user_id, namespace), [])[-limit:]

    memory = Memory()
    learner = AutomationLearning()
    learner.memory_client = memory

    await learner.log_proposal("owner-a", {"command": "turn on office light"})
    assert await learner.learn_patterns("owner-a") == []

    for _ in range(3):
        await learner.log_action(
            "owner-a", "light.turn_on", "light.office", "2026-12-20T07:00:00+02:00"
        )
    patterns = await learner.learn_patterns("owner-a")
    assert len(patterns) == 1
    assert patterns[0]["action"] == "light.turn_on"
    assert patterns[0]["executable"] is False


@pytest.mark.asyncio
async def test_device_control_rejects_non_object_data_before_home_assistant_access(monkeypatch):
    monkeypatch.setattr(ha, "is_home_assistant_owner", lambda _user: True)
    state = AsyncMock()
    monkeypatch.setattr(ha, "ha_get_state", state)

    with pytest.raises(ValueError, match="device_action_data_invalid"):
        await tool_registry.tool_device_control(
            "owner-a",
            '{"entity_id":"light.office","service":"light.turn_on","data":[]}',
        )

    state.assert_not_awaited()
