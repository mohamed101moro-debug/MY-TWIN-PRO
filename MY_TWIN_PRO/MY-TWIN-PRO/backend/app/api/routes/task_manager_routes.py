from typing import Literal, Optional

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel, Field

from app.api.dependencies.auth import get_current_user_id

router = APIRouter(prefix="/api/pass", tags=["pass"])


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=180)
    due_date: Optional[str] = None
    priority: Literal["low", "medium", "high"] = "medium"


@router.post("/tasks/create")
async def create_task(req: TaskCreate, user_id: str = Depends(get_current_user_id)):
    from app.features.task_manager.pass_orchestrator import pass_assistant
    return await pass_assistant.create_task(user_id, req.title, req.due_date, req.priority)


@router.get("/tasks")
async def list_tasks(user_id: str = Depends(get_current_user_id)):
    from app.features.task_manager.pass_orchestrator import pass_assistant
    return await pass_assistant.list_tasks(user_id)


@router.post("/tasks/complete")
async def complete_task(
    task_id: str = Query(..., min_length=1),
    user_id: str = Depends(get_current_user_id),
):
    from app.features.task_manager.pass_orchestrator import pass_assistant
    return await pass_assistant.complete_task(user_id, task_id)


@router.get("/dashboard")
async def dashboard(user_id: str = Depends(get_current_user_id)):
    from app.features.task_manager.pass_orchestrator import pass_assistant
    return await pass_assistant.get_dashboard(user_id)


@router.get("/weather")
async def weather(city: str = "Cairo", lang: str = "ar"):
    from app.features.task_manager.pass_orchestrator import pass_assistant
    return await pass_assistant._get_weather(city)


@router.get("/habits")
async def habits(user_id: str = Depends(get_current_user_id)):
    from app.features.task_manager.pass_orchestrator import pass_assistant
    return await pass_assistant.habit.get_daily_habits(user_id)


@router.post("/habits/track")
async def track_habit(
    habit_name: str = Query(..., min_length=1, max_length=120),
    progress: int = Query(..., ge=0, le=100),
    user_id: str = Depends(get_current_user_id),
):
    from app.features.task_manager.pass_orchestrator import pass_assistant
    return await pass_assistant.habit.track_habit(user_id, habit_name, progress)
