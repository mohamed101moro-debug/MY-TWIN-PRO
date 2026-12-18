"""Authenticated AI Connector Hub API for Twin Eye clients."""
from typing import List, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.dependencies.auth import get_current_user_id, get_user_tier
from app.infrastructure.ai.ai_gateway import MAX_PARALLEL_MODELS, ai_gateway
from app.domain.services.limits_service import check_message_limit

router = APIRouter(prefix="/api/twin-eye/ai", tags=["twin-eye-ai"])
SUPPORTED_TASKS = {"general", "emotional", "coding", "business", "study", "coaching"}


class AIExecuteRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=12000)
    task: Literal["general", "emotional", "coding", "business", "study", "coaching"] = "general"
    mode: Literal["single", "parallel"] = "single"
    selected_models: List[str] = Field(default_factory=list)


@router.get("/catalog")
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


@router.post("/execute")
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

    try:
        if request.mode == "single":
            if len(request.selected_models) > 1:
                raise HTTPException(status_code=422, detail="single_mode_accepts_one_model")
            allowed, remaining = await check_message_limit(user_id, tier)
            if not allowed:
                raise HTTPException(status_code=429, detail={"error": "DAILY_LIMIT", "remaining": 0})
            selected_model = request.selected_models[0] if request.selected_models else None
            response, provider = await ai_gateway.route(
                prompt=request.prompt,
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
            }

        if not 2 <= len(request.selected_models) <= MAX_PARALLEL_MODELS:
            raise HTTPException(status_code=422, detail="parallel_mode_requires_two_or_three_models")
        allowed, remaining = await check_message_limit(user_id, tier)
        if not allowed:
            raise HTTPException(status_code=429, detail={"error": "DAILY_LIMIT", "remaining": 0})
        results = await ai_gateway.route_many(
            prompt=request.prompt,
            selected_models=request.selected_models,
            task=request.task,
            user_id=user_id,
            tier=tier,
        )
        return {"request_id": request_id, "mode": "parallel", "results": results}
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
