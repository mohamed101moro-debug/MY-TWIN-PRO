"""Authenticated Twin Eye API backed by MyTwin identity and continuity services."""
from datetime import datetime
from typing import List, Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies.auth import get_current_user_id, get_user_tier
from app.infrastructure.ai.ai_gateway import MAX_PARALLEL_MODELS, ai_gateway
from app.domain.services.limits_service import check_message_limit
from app.features.twin_eye.mytwin_context_bridge import (
    MyTwinContextUnavailable,
    build_mytwin_context_prompt,
    mytwin_context_bridge,
)

router = APIRouter(prefix="/api/twin-eye", tags=["twin-eye"])
SUPPORTED_TASKS = {"general", "emotional", "coding", "business", "study", "coaching"}


class AIExecuteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(..., min_length=1, max_length=12000)
    task: Literal["general", "emotional", "coding", "business", "study", "coaching"] = "general"
    mode: Literal["single", "parallel"] = "single"
    selected_models: List[str] = Field(default_factory=list, max_length=MAX_PARALLEL_MODELS)
    use_mytwin_context: bool = True
    lang: Literal["ar", "en"] = "ar"



class TwinEyeContextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(..., min_length=1, max_length=2000)
    lang: Literal["ar", "en"] = "ar"

class TwinEyeMemoryEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_type: Literal[
        "task_completed", "task_failed", "device_connected", "user_confirmed_note",
    ]
    summary: str = Field(..., min_length=1, max_length=500)
    device_id: str = Field(default="", max_length=128)
    occurred_at: Optional[datetime] = None
    remember: Literal[True]


async def _contextualize_prompt(
    prompt: str, user_id: str, lang: str,
) -> tuple[str, bool]:
    context = await mytwin_context_bridge.get_context(
        user_id=user_id, query=prompt[:2000], lang=lang, memory_limit=5,
    )
    return build_mytwin_context_prompt(prompt, context), True


@router.get("/ai/catalog")
async def get_ai_catalog(
    task: str = "general",
    user_id: str = Depends(get_current_user_id),
    tier: str = Depends(get_user_tier),
):
    if task not in SUPPORTED_TASKS:
        raise HTTPException(status_code=422, detail="unsupported_task")
    return {
        "task": task,
        "tier": tier,
        "mode_options": ["single", "parallel"],
        "max_parallel_models": MAX_PARALLEL_MODELS,
        "models": ai_gateway.catalog(task),
    }


@router.post("/context")
async def get_mytwin_context(
    request: TwinEyeContextRequest,
    user_id: str = Depends(get_current_user_id),
):
    try:
        return await mytwin_context_bridge.get_context(
            user_id=user_id, query=request.query, lang=request.lang, memory_limit=5,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MyTwinContextUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/memory/events")
async def remember_twin_eye_event(
    request: TwinEyeMemoryEvent,
    user_id: str = Depends(get_current_user_id),
):
    """Persist only an explicitly user-approved summary in MyTwin's existing memory."""
    try:
        memory_id = await mytwin_context_bridge.remember_event(
            user_id=user_id,
            event_type=request.event_type,
            summary=request.summary,
            device_id=request.device_id,
            occurred_at=request.occurred_at.isoformat() if request.occurred_at else "",
        )
        return {"status": "remembered", "memory_id": memory_id, "memory_owner": "mytwin"}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MyTwinContextUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/ai/execute")
async def execute_ai(
    request: AIExecuteRequest,
    user_id: str = Depends(get_current_user_id),
    tier: str = Depends(get_user_tier),
):
    request_id = uuid4().hex
    if request.task not in SUPPORTED_TASKS:
        raise HTTPException(status_code=422, detail="unsupported_task")
    if len(request.selected_models) > MAX_PARALLEL_MODELS:
        raise HTTPException(status_code=422, detail="too_many_selected_models")

    if request.mode == "single" and len(request.selected_models) > 1:
        raise HTTPException(status_code=422, detail="single_mode_accepts_one_model")
    if request.mode == "parallel" and not 2 <= len(request.selected_models) <= MAX_PARALLEL_MODELS:
        raise HTTPException(status_code=422, detail="parallel_mode_requires_two_or_three_models")
    if request.mode not in {"single", "parallel"}:
        raise HTTPException(status_code=422, detail="unsupported_execution_mode")

    try:
        allowed, remaining = await check_message_limit(user_id, tier)
        if not allowed:
            raise HTTPException(status_code=429, detail={"error": "DAILY_LIMIT", "remaining": 0})

        prompt = request.prompt
        context_attached = False
        if request.use_mytwin_context:
            prompt, context_attached = await _contextualize_prompt(
                prompt, user_id, request.lang,
            )

        if request.mode == "single":
            selected_model = request.selected_models[0] if request.selected_models else None
            response, provider = await ai_gateway.route(
                prompt=prompt,
                task=request.task,
                user_id=user_id,
                tier=tier,
                selected_model=selected_model,
            )
            return {
                "request_id": request_id,
                "mode": "single",
                "model_id": selected_model,
                "provider": provider,
                "response": response,
                "context": {"source": "mytwin", "attached": context_attached},
            }

        results = await ai_gateway.route_many(
            prompt=prompt,
            selected_models=request.selected_models,
            task=request.task,
            user_id=user_id,
            tier=tier,
        )
        return {
            "request_id": request_id,
            "mode": "parallel",
            "results": results,
            "context": {"source": "mytwin", "attached": context_attached},
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MyTwinContextUnavailable as exc:
        raise HTTPException(status_code=503, detail="MYTWIN_CONTEXT_UNAVAILABLE") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
