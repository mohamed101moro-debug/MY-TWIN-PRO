"""Goals API backed by the canonical public.user_goals table."""
import logging
from datetime import datetime, timezone
from typing import Optional, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.dependencies.auth import get_current_user_id
from app.infrastructure.database.supabase_client import get_db

logger = logging.getLogger("goals_routes")
router = APIRouter(prefix="/api/goals", tags=["goals"])


class AddGoalBody(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    category: str = Field("general", max_length=64)
    priority: int = Field(1, ge=1, le=5)
    deadline: Optional[str] = None


class UpdateGoalBody(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    progress: Optional[int] = Field(None, ge=0, le=100)
    status: Optional[Literal["pending", "active", "paused", "completed", "cancelled"]] = None
    priority: Optional[int] = Field(None, ge=1, le=5)
    deadline: Optional[str] = None


def _db():
    return get_db()


@router.get("/")
async def get_goals(user_id: str = Depends(get_current_user_id)):
    try:
        result = _db().table("user_goals").select(
            "id,user_id,title,status,progress,category,priority,deadline,created_at,updated_at"
        ).eq("user_id", user_id).order("created_at", desc=True).execute()
        return result.data or []
    except Exception as exc:
        logger.error("Goals read failed (%s)", type(exc).__name__)
        raise HTTPException(503, "GOALS_STORE_UNAVAILABLE") from exc


@router.post("/")
async def add_goal(body: AddGoalBody, user_id: str = Depends(get_current_user_id)):
    payload = {
        "user_id": user_id,
        "title": body.title.strip(),
        "status": "active",
        "progress": 0,
        "category": body.category,
        "priority": body.priority,
        "deadline": body.deadline,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        result = _db().table("user_goals").insert(payload).select(
            "id,user_id,title,status,progress,category,priority,deadline,created_at,updated_at"
        ).execute()
        if not result.data:
            raise RuntimeError("goal_insert_not_confirmed")
        try:
            from app.memory.emotional.emotional_memory import store_emotional_memory
            await store_emotional_memory(
                user_id=user_id,
                expressed_text=f"هدف جديد: {body.title}",
                detected_emotion={"primary": "motivated", "intensity": 0.8, "valence": 0.7},
                trigger="goal_created",
            )
        except Exception as exc:
            logger.debug("Goal memory event skipped (%s)", type(exc).__name__)
        try:
            from app.events.event_bus import emit
            await emit({"type": "goal_created", "user_id": user_id, "title": body.title})
        except Exception as exc:
            logger.debug("Goal event skipped (%s)", type(exc).__name__)
        return result.data[0]
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Goal create failed (%s)", type(exc).__name__)
        raise HTTPException(503, "GOAL_CREATE_FAILED") from exc


@router.put("/{goal_id}")
async def update_goal(goal_id: str, body: UpdateGoalBody, user_id: str = Depends(get_current_user_id)):
    payload = body.model_dump(exclude_unset=True)
    if not payload:
        raise HTTPException(400, "EMPTY_GOAL_UPDATE")
    payload["updated_at"] = datetime.now(timezone.utc).isoformat()
    try:
        result = _db().table("user_goals").update(payload).eq(
            "id", goal_id
        ).eq("user_id", user_id).select(
            "id,title,status,progress,category,priority,deadline"
        ).execute()
        if not result.data:
            raise HTTPException(404, "GOAL_NOT_FOUND")
        if payload.get("status") == "completed":
            try:
                from app.memory.emotional.emotional_memory import store_emotional_memory
                from app.events.event_bus import emit
                title = result.data[0].get("title", "هدف")
                await store_emotional_memory(
                    user_id=user_id,
                    expressed_text=f"أكملت هدف: {title}",
                    detected_emotion={"primary": "joy", "intensity": 0.9, "valence": 0.8},
                    trigger="goal_completed",
                )
                await emit({"type": "goal_completed", "user_id": user_id, "goal_id": goal_id, "title": title})
            except Exception as exc:
                logger.debug("Goal completion event skipped (%s)", type(exc).__name__)
        return result.data[0]
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Goal update failed (%s)", type(exc).__name__)
        raise HTTPException(503, "GOAL_UPDATE_FAILED") from exc


@router.delete("/{goal_id}")
async def delete_goal(goal_id: str, user_id: str = Depends(get_current_user_id)):
    try:
        result = _db().table("user_goals").delete().eq("id", goal_id).eq("user_id", user_id).select("id").execute()
        if not result.data:
            raise HTTPException(404, "GOAL_NOT_FOUND")
        return {"status": "deleted", "id": goal_id}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Goal delete failed (%s)", type(exc).__name__)
        raise HTTPException(503, "GOAL_DELETE_FAILED") from exc


@router.get("/stats")
async def get_goal_stats(user_id: str = Depends(get_current_user_id)):
    try:
        result = _db().table("user_goals").select("status,progress,priority").eq("user_id", user_id).execute()
        goals = result.data or []
        return {
            "active": sum(1 for goal in goals if goal.get("status") == "active"),
            "completed": sum(1 for goal in goals if goal.get("status") == "completed"),
            "avg_progress": round(sum(int(goal.get("progress") or 0) for goal in goals) / len(goals), 2) if goals else 0,
        }
    except Exception as exc:
        logger.error("Goal stats failed (%s)", type(exc).__name__)
        raise HTTPException(503, "GOALS_STATS_UNAVAILABLE") from exc
