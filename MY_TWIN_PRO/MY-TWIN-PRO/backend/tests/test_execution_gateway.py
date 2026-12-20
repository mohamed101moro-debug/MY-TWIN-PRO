"""Execution policy, approval, and PASS ownership regression tests."""
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
import hashlib
import json

import pytest

from app.features.tools.approval_service import approval_service, ApprovalStoreUnavailable
from app.features.tools.execution_gateway import ExecutionGateway
from app.features.tools.execution_policy import execution_policy
from app.features.tools.tool_registry import ToolRegistry
from app.features.tools.capability_registry import CapabilityRegistry


def approval_payload_hash(message, tier):
    payload = {"message": message[:12000], "tier": tier}
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def register_high_risk_tool(name="test_device_unlock"):
    async def action(user_id, message):
        return "device action completed"

    ToolRegistry.register(
        name, action,
        description="Test device action",
        risk_level="high",
        requires_approval=True,
        capabilities=["device.control"],
        allowed_tiers=["premium", "pro", "yearly"],
    )
    return name


def cleanup_tool(name):
    ToolRegistry._tools.pop(name, None)
    CapabilityRegistry._capabilities.pop(name, None)


def test_policy_requires_approval_for_device_control():
    decision = execution_policy.evaluate(
        "device.unlock",
        {
            "risk_level": "high",
            "requires_approval": True,
            "capabilities": ["device.control"],
            "allowed_tiers": ["premium"],
        },
        "premium",
    )
    assert decision["decision"] == "require_approval"


def test_policy_denies_undeclared_or_unknown_capabilities():
    missing = execution_policy.evaluate(
        "custom.tool",
        {"risk_level": "low", "requires_approval": False, "capabilities": []},
        "free",
    )
    unknown = execution_policy.evaluate(
        "custom.tool",
        {"risk_level": "low", "requires_approval": False, "capabilities": ["unregistered.action"]},
        "free",
    )
    assert missing["decision"] == "deny"
    assert unknown["decision"] == "deny"


@pytest.mark.asyncio
async def test_high_risk_tool_is_not_called_before_approval(monkeypatch):
    tool_name = register_high_risk_tool()
    gateway = ExecutionGateway()
    async def create_approval(**kwargs):
        return {"id": "approval-001", "summary": kwargs["summary"], "expires_at": "later"}
    monkeypatch.setattr(approval_service, "create", create_approval)
    executor = AsyncMock(return_value="should not run")
    try:
        result = await gateway.execute(
            tool_name, "unlock the front door", "user-a", "premium", executor,
        )
        assert result["status"] == "approval_required"
        assert result["approval_id"] == "approval-001"
        executor.assert_not_awaited()
    finally:
        cleanup_tool(tool_name)


@pytest.mark.asyncio
async def test_high_risk_tool_fails_closed_if_approval_store_is_unavailable(monkeypatch):
    tool_name = register_high_risk_tool("test_device_store_failure")
    gateway = ExecutionGateway()
    async def unavailable(**kwargs):
        raise ApprovalStoreUnavailable("offline")
    monkeypatch.setattr(approval_service, "create", unavailable)
    executor = AsyncMock(return_value="should not run")
    try:
        result = await gateway.execute(
            tool_name, "run device action", "user-a", "premium", executor,
        )
        assert result == {"status": "blocked", "reason": "approval_store_unavailable"}
        executor.assert_not_awaited()
    finally:
        cleanup_tool(tool_name)


@pytest.mark.asyncio
async def test_low_risk_registered_tool_executes_without_approval():
    gateway = ExecutionGateway()
    executor = AsyncMock(return_value="read-only result")
    result = await gateway.execute(
        "emotional_state", "read my current state", "user-a", "free", executor,
    )
    assert result == "read-only result"
    executor.assert_awaited_once()


@pytest.mark.asyncio
async def test_approval_resume_rechecks_current_tier(monkeypatch):
    tool_name = register_high_risk_tool("test_device_tier_recheck")
    gateway = ExecutionGateway()
    record = {
        "id": "approval-002",
        "status": "approved",
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat(),
        "tool_name": tool_name,
        "payload": {"message": "unlock", "tier": "premium"},
        "payload_hash": approval_payload_hash("unlock", "premium"),
    }
    monkeypatch.setattr(approval_service, "get", AsyncMock(return_value=record))
    monkeypatch.setattr(approval_service, "claim", AsyncMock(return_value=record))
    fail = AsyncMock(return_value=True)
    monkeypatch.setattr(approval_service, "fail", fail)
    executor = AsyncMock(return_value="should not run")
    try:
        result = await gateway.resume("approval-002", "user-a", "free", executor)
        assert result["status"] == "denied"
        assert result["reason"] == "tier_not_allowed"
        executor.assert_not_awaited()
        fail.assert_awaited_once()
    finally:
        cleanup_tool(tool_name)


@pytest.mark.asyncio
async def test_approved_action_is_claimed_once_and_audited(monkeypatch):
    tool_name = register_high_risk_tool("test_device_approved_once")
    gateway = ExecutionGateway()
    record = {
        "id": "approval-003",
        "status": "approved",
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat(),
        "tool_name": tool_name,
        "payload": {"message": "unlock", "tier": "premium"},
        "payload_hash": approval_payload_hash("unlock", "premium"),
    }
    monkeypatch.setattr(approval_service, "get", AsyncMock(return_value=record))
    claim = AsyncMock(side_effect=[record, None])
    monkeypatch.setattr(approval_service, "claim", claim)
    monkeypatch.setattr(approval_service, "complete", AsyncMock(return_value=True))
    executor = AsyncMock(return_value="device action completed")
    try:
        result = await gateway.resume("approval-003", "user-a", "premium", executor)
        assert result == {"status": "executed", "result": "device action completed"}
        replay = await gateway.resume("approval-003", "user-a", "premium", executor)
        assert replay == {"status": "already_claimed_or_resolved"}
        executor.assert_awaited_once()
        approval_service.complete.assert_awaited_once()
    finally:
        cleanup_tool(tool_name)


def test_pass_task_create_model_does_not_accept_client_user_id():
    from app.api.routes.task_manager_routes import TaskCreate

    request = TaskCreate(title="Private task", priority="high")
    assert request.title == "Private task"
    assert "user_id" not in TaskCreate.model_fields


@pytest.mark.asyncio
async def test_pass_task_update_is_scoped_to_both_task_and_user():
    from types import SimpleNamespace
    from app.features.task_manager.pass_orchestrator import PASSOrchestrator

    filters = []

    class Query:
        def update(self, value): return self
        def eq(self, key, value):
            filters.append((key, value))
            return self
        def select(self, fields): return self
        def execute(self): return SimpleNamespace(data=[{"id": "task-1"}])

    class DB:
        def table(self, name):
            assert name == "tasks"
            return Query()

    orchestrator = PASSOrchestrator()
    orchestrator._get_db = lambda: DB()
    result = await orchestrator._update_task_in_db(
        "owner-1", "task-1", {"status": "completed"},
    )
    assert result is True
    assert ("id", "task-1") in filters
    assert ("user_id", "owner-1") in filters


def test_mytwin_constitution_blocks_gateway_bypass_and_raw_media_persistence():
    from app.engine.constitution.constitution_engine import constitution_engine

    bypass = constitution_engine.check_tool_execution(
        "device.capture",
        {
            "enabled": True,
            "capabilities": ["device.control"],
            "bypass_gateway": True,
        },
    )
    raw_media = constitution_engine.check_tool_execution(
        "camera.capture",
        {
            "enabled": True,
            "capabilities": ["camera.capture"],
            "raw_media_persistence": True,
        },
    )
    prohibited = constitution_engine.check_tool_execution(
        "custom.export",
        {
            "enabled": True,
            "capabilities": ["cross_user.data"],
        },
    )

    assert bypass == {"allowed": False, "reason": "constitution_boundary_violation"}
    assert raw_media == {"allowed": False, "reason": "constitution_boundary_violation"}
    assert prohibited == {"allowed": False, "reason": "constitution_prohibited_capability"}


@pytest.mark.asyncio
async def test_execution_gateway_enforces_mytwin_constitution_before_policy():
    tool_name = "test_constitution_bypass"
    async def action(user_id, message):
        return "must never run"

    ToolRegistry.register(
        tool_name, action,
        description="Test prohibited bypass",
        risk_level="low",
        requires_approval=False,
        capabilities=["code.generate"],
        side_effects=False,
    )
    ToolRegistry._tools[tool_name]["bypass_gateway"] = True
    executor = AsyncMock(return_value="must never run")
    try:
        result = await ExecutionGateway().execute(
            tool_name, "execute", "user-a", "free", executor,
        )
        assert result == {
            "status": "denied",
            "reason": "constitution_boundary_violation",
        }
        executor.assert_not_awaited()
    finally:
        cleanup_tool(tool_name)


@pytest.mark.asyncio
async def test_approval_resume_rejects_tampered_payload(monkeypatch):
    tool_name = register_high_risk_tool("test_device_payload_tamper")
    gateway = ExecutionGateway()
    record = {
        "id": "approval-tampered",
        "status": "approved",
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat(),
        "tool_name": tool_name,
        "payload": {"message": "unlock the back door", "tier": "premium"},
        "payload_hash": approval_payload_hash("unlock the front door", "premium"),
    }
    monkeypatch.setattr(approval_service, "get", AsyncMock(return_value=record))
    monkeypatch.setattr(approval_service, "claim", AsyncMock(return_value=record))
    fail = AsyncMock(return_value=True)
    monkeypatch.setattr(approval_service, "fail", fail)
    executor = AsyncMock(return_value="must not execute")
    try:
        result = await gateway.resume("approval-tampered", "user-a", "premium", executor)
        assert result == {
            "status": "denied",
            "reason": "approval_payload_integrity_failed",
        }
        executor.assert_not_awaited()
        fail.assert_awaited_once()
    finally:
        cleanup_tool(tool_name)


@pytest.mark.asyncio
async def test_approval_idor_does_not_claim_another_users_approval(monkeypatch):
    gateway = ExecutionGateway()
    monkeypatch.setattr(approval_service, "get", AsyncMock(return_value=None))
    claim = AsyncMock()
    monkeypatch.setattr(approval_service, "claim", claim)
    executor = AsyncMock(return_value="must not execute")

    result = await gateway.resume("approval-owned-by-user-a", "user-b", "premium", executor)

    assert result == {"status": "not_found"}
    claim.assert_not_awaited()
    executor.assert_not_awaited()
