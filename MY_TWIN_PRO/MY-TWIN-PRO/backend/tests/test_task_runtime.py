"""Persistent task runtime validation and orchestration regression tests."""
from unittest.mock import AsyncMock

import pytest

from app.features.tools.task_runtime import TaskRuntime, TaskRuntimeError


def valid_steps():
    return [
        {"step_key": "prepare", "tool_name": "study", "message": "prepare context", "depends_on": []},
        {"step_key": "execute", "tool_name": "business", "message": "execute plan", "depends_on": ["prepare"]},
    ]


def test_dag_accepts_valid_dependencies():
    TaskRuntime._validate_dag(valid_steps())


@pytest.mark.parametrize("steps,code", [
    ([{"step_key":"a","tool_name":"study","message":"x","depends_on":["missing"]}], "unknown_or_self_dependency"),
    ([{"step_key":"a","tool_name":"study","message":"x","depends_on":["a"]}], "unknown_or_self_dependency"),
    ([
        {"step_key":"a","tool_name":"study","message":"x","depends_on":["b"]},
        {"step_key":"b","tool_name":"study","message":"y","depends_on":["a"]},
    ], "dependency_cycle"),
])
def test_dag_rejects_invalid_dependencies(steps, code):
    with pytest.raises(TaskRuntimeError) as error:
        TaskRuntime._validate_dag(steps)
    assert error.value.code == code


def test_dag_rejects_duplicate_step_keys():
    steps = [
        {"step_key":"same","tool_name":"study","message":"x","depends_on":[]},
        {"step_key":"same","tool_name":"study","message":"y","depends_on":[]},
    ]
    with pytest.raises(TaskRuntimeError, match="duplicate_step_key"):
        TaskRuntime._validate_dag(steps)


@pytest.mark.asyncio
async def test_create_run_uses_server_identity_and_idempotency_rpc(monkeypatch):
    from types import SimpleNamespace
    from app.features.tools import task_runtime as module

    calls = []
    class DB:
        def rpc(self, name, args):
            calls.append((name, args))
            return self
        def execute(self):
            return SimpleNamespace(data={"created": True, "run": {"id":"run-1","status":"pending"}})

    monkeypatch.setattr(module, "get_db", lambda: DB())
    runtime = TaskRuntime()
    result = await runtime.create_run("auth-user", "Test plan", valid_steps(), "request-key-001")
    assert result["id"] == "run-1"
    assert result["created"] is True
    assert calls[0][0] == "create_twin_task_run"
    assert calls[0][1]["p_user_id"] == "auth-user"
    assert calls[0][1]["p_idempotency_key"] == "request-key-001"
    assert all("user_id" not in step for step in calls[0][1]["p_steps"])


@pytest.mark.asyncio
async def test_advance_completes_ready_steps_in_order(monkeypatch):
    from app.features.tools import task_runtime as module
    from app.features.tools.tool_executor import tool_executor

    runtime = TaskRuntime()
    statuses = {"prepare":"pending","execute":"pending"}
    queue = [
        {"id":"step-1","run_id":"run-1","step_key":"prepare","tool_name":"study","message":"prepare","lease_token":"lease-1"},
        {"id":"step-2","run_id":"run-1","step_key":"execute","tool_name":"business","message":"execute","lease_token":"lease-2"},
    ]
    async def get_run(user_id, run_id):
        return {"id":run_id,"status":"completed" if all(v=="completed" for v in statuses.values()) else "running"}
    async def claim(user_id, run_id):
        return queue.pop(0) if queue else None
    async def transition(step, user_id, status, **kwargs):
        statuses[step["step_key"]] = status
    monkeypatch.setattr(runtime, "get_run", get_run)
    monkeypatch.setattr(runtime, "_claim", claim)
    monkeypatch.setattr(runtime, "_transition", transition)
    execute = AsyncMock(side_effect=["prepared","executed"])
    monkeypatch.setattr(tool_executor, "execute", execute)

    result = await runtime.advance("user-1", "run-1", "premium")
    assert result["status"] == "completed"
    assert statuses == {"prepare":"completed","execute":"completed"}
    assert execute.await_count == 2


@pytest.mark.asyncio
async def test_advance_pauses_when_step_requires_approval(monkeypatch):
    from app.features.tools.tool_executor import tool_executor

    runtime = TaskRuntime()
    step = {"id":"step-1","run_id":"run-1","step_key":"device","tool_name":"device.unlock","message":"unlock","lease_token":"lease-1"}
    transitions = []
    reads = 0
    async def get_run(user_id, run_id):
        nonlocal reads
        reads += 1
        return {"id":run_id,"status":"running" if reads == 1 else "waiting_approval"}
    claim = AsyncMock(return_value=step)
    transition = AsyncMock()
    monkeypatch.setattr(runtime, "get_run", get_run)
    monkeypatch.setattr(runtime, "_claim", claim)
    monkeypatch.setattr(runtime, "_transition", transition)
    execute = AsyncMock(return_value={"status":"approval_required","approval_id":"approval-1"})
    monkeypatch.setattr(tool_executor, "execute", execute)

    result = await runtime.advance("user-1", "run-1", "premium")
    assert result["status"] == "waiting_approval"
    transition.assert_awaited_once()
    assert transition.await_args.args[2] == "waiting_approval"
    assert transition.await_args.kwargs["approval_id"] == "approval-1"
    claim.assert_awaited_once()


@pytest.mark.asyncio
async def test_advance_does_not_continue_after_failed_step(monkeypatch):
    from app.features.tools.tool_executor import tool_executor

    runtime = TaskRuntime()
    step = {"id":"step-1","run_id":"run-1","step_key":"first","tool_name":"study","message":"do it","lease_token":"lease-1"}
    reads = 0
    async def get_run(user_id, run_id):
        nonlocal reads
        reads += 1
        return {"id":run_id,"status":"running" if reads == 1 else "failed"}
    claim = AsyncMock(return_value=step)
    transition = AsyncMock()
    monkeypatch.setattr(runtime, "get_run", get_run)
    monkeypatch.setattr(runtime, "_claim", claim)
    monkeypatch.setattr(runtime, "_transition", transition)
    execute = AsyncMock(return_value=None)
    monkeypatch.setattr(tool_executor, "execute", execute)

    await runtime.advance("user-1", "run-1", "free")
    claim.assert_awaited_once()
    assert transition.await_args.args[2] == "failed"


def test_migration_contains_atomic_lease_and_user_scoping():
    from pathlib import Path
    migration = Path(__file__).parents[1] / "supabase/migrations/20261219000500_persistent_task_runtime.sql"
    source = migration.read_text(encoding="utf-8")
    assert "for update skip locked" in source.lower()
    assert "lease_token=p_lease_token" in source
    assert "auth.uid() = user_id" in source
    assert "unique (user_id, idempotency_key)" in source
