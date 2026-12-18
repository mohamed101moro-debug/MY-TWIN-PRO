"""Authenticated API for persistent, resumable Twin Eye task runs."""
from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies.auth import get_current_user_id, get_user_tier
from app.features.tools.task_runtime import task_runtime, TaskRuntimeError

router = APIRouter(prefix="/api/agent/runs", tags=["agent-task-runs"])


class TaskStepInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step_key: str = Field(..., min_length=1, max_length=64)
    tool_name: str = Field(..., min_length=1, max_length=100)
    message: str = Field(..., min_length=1, max_length=12000)
    depends_on: List[str] = Field(default_factory=list, max_length=32)


class TaskRunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(..., min_length=1, max_length=180)
    steps: List[TaskStepInput] = Field(..., min_length=1, max_length=32)


def _raise_runtime_error(exc: TaskRuntimeError):
    raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc


@router.post("")
async def create_task_run(
    body: TaskRunCreate,
    user_id: str = Depends(get_current_user_id),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
):
    try:
        return await task_runtime.create_run(
            user_id=user_id,
            title=body.title,
            steps=[step.model_dump() for step in body.steps],
            idempotency_key=idempotency_key or "",
        )
    except TaskRuntimeError as exc:
        _raise_runtime_error(exc)


@router.get("/{run_id}")
async def get_task_run(run_id: str, user_id: str = Depends(get_current_user_id)):
    try:
        return await task_runtime.get_run(user_id, run_id)
    except TaskRuntimeError as exc:
        _raise_runtime_error(exc)


@router.post("/{run_id}/advance")
async def advance_task_run(
    run_id: str,
    user_id: str = Depends(get_current_user_id),
    tier: str = Depends(get_user_tier),
):
    try:
        return await task_runtime.advance(user_id, run_id, tier)
    except TaskRuntimeError as exc:
        _raise_runtime_error(exc)


@router.post("/{run_id}/cancel")
async def cancel_task_run(run_id: str, user_id: str = Depends(get_current_user_id)):
    try:
        if not await task_runtime.cancel(user_id, run_id):
            raise HTTPException(status_code=409, detail="task_run_not_cancellable")
        return await task_runtime.get_run(user_id, run_id)
    except TaskRuntimeError as exc:
        _raise_runtime_error(exc)
