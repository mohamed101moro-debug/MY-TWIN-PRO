import pytest
from fastapi import HTTPException
from unittest.mock import AsyncMock

from app.api.routes import task_manager_routes


@pytest.mark.asyncio
async def test_task_routes_always_pass_authenticated_owner(monkeypatch):
    from app.features.task_manager import pass_orchestrator

    fake = type("FakePASS", (), {})()
    fake.create_task = AsyncMock(return_value={"task": {"id": "task-1"}, "persisted": True})
    fake.list_tasks = AsyncMock(return_value={"tasks": []})
    fake.complete_task = AsyncMock(return_value={"task": {"id": "task-1"}, "persisted": True})
    fake.reopen_task = AsyncMock(return_value={"task": {"id": "task-1"}, "persisted": True})
    monkeypatch.setattr(pass_orchestrator, "pass_assistant", fake)

    created = await task_manager_routes.create_task(
        task_manager_routes.TaskCreate(title="Scoped task"), user_id="owner-a"
    )
    listed = await task_manager_routes.list_tasks(user_id="owner-a")
    completed = await task_manager_routes.complete_task(task_id="task-1", user_id="owner-a")
    reopened = await task_manager_routes.reopen_task(task_id="task-1", user_id="owner-a")

    assert created["task"]["id"] == "task-1"
    assert listed["tasks"] == []
    assert completed["persisted"] is True
    assert reopened["persisted"] is True
    fake.create_task.assert_awaited_once_with("owner-a", "Scoped task", None, "medium")
    fake.list_tasks.assert_awaited_once_with("owner-a")
    fake.complete_task.assert_awaited_once_with("owner-a", "task-1")
    fake.reopen_task.assert_awaited_once_with("owner-a", "task-1")


@pytest.mark.asyncio
async def test_task_create_fails_closed_when_persistence_fails(monkeypatch):
    from app.features.task_manager import pass_orchestrator

    fake = type("FakePASS", (), {})()
    fake.create_task = AsyncMock(return_value={"error": "task_store_unavailable", "persisted": False})
    monkeypatch.setattr(pass_orchestrator, "pass_assistant", fake)

    with pytest.raises(HTTPException) as error:
        await task_manager_routes.create_task(
            task_manager_routes.TaskCreate(title="No phantom task"), user_id="owner-a"
        )
    assert error.value.status_code == 503
    assert error.value.detail == "task_store_unavailable"
