from fastapi import APIRouter, HTTPException, Query, Depends
from typing import Any, Dict
import json
from app.api.dependencies.user_scope import enforce_user_scope
from app.api.dependencies.capabilities import require_daily_feature
from pydantic import BaseModel, Field
from app.api.dependencies.auth import get_current_user_id, get_user_tier

router = APIRouter(prefix="/api/smart-home", tags=["smart-home"], dependencies=[Depends(enforce_user_scope)])

class CommandRequest(BaseModel):
    user_id: str
    command: str = Field(..., min_length=1, max_length=2000)
    lang: str = Field("ar", max_length=8)


class DeviceActionRequest(BaseModel):
    entity_id: str = Field(..., min_length=3, max_length=120)
    service: str = Field(..., min_length=3, max_length=80)
    data: Dict[str, Any] = Field(default_factory=dict)

@router.post("/command", dependencies=[Depends(require_daily_feature("smart_home"))])
async def process_command(req: CommandRequest):
    from app.features.smart_home.smart_home_orchestrator import smart_home
    return await smart_home.process_command(req.user_id, req.command, req.lang)

@router.get("/status")
async def get_status(user_id: str = Query(...)):
    from app.features.smart_home.smart_home_orchestrator import smart_home
    return await smart_home.get_status(user_id)

@router.get("/environment/{user_id}")
async def get_environment(user_id: str, lang: str = "ar"):
    from app.features.smart_home.smart_home_orchestrator import smart_home
    await smart_home._inject_dependencies()
    return await smart_home.environment.build_world_model(user_id, lang)

@router.get("/predictions/{user_id}")
async def get_predictions(user_id: str):
    from app.features.smart_home.smart_home_orchestrator import smart_home
    await smart_home._inject_dependencies()
    env = await smart_home.environment.build_world_model(user_id)
    return await smart_home.predictive.predict(env)

@router.get("/personality/{emotion}")
async def get_personality(emotion: str = "neutral"):
    from app.features.smart_home.smart_home_orchestrator import smart_home
    return smart_home.personality.get_environment_for_emotion(emotion)

@router.post("/automation/suggest", dependencies=[Depends(require_daily_feature("smart_home"))])
async def suggest_automation(user_id: str = Query(...), lang: str = "ar"):
    from app.features.smart_home.smart_home_orchestrator import smart_home
    await smart_home._inject_dependencies()
    return {"suggestions": await smart_home.automation.learn_patterns(user_id, lang)}


@router.get("/devices")
async def list_home_assistant_devices(user_id: str = Depends(get_current_user_id)):
    from app.features.smart_home.device_controllers import (
        connection_status, ha_check_connection, discover_devices,
    )
    status = connection_status(user_id)
    if not status["authorized_owner"]:
        raise HTTPException(status_code=403, detail="HOME_ASSISTANT_OWNER_REQUIRED")
    if not status["configured"]:
        return {"connection": status, "devices": []}
    connected = await ha_check_connection(user_id)
    status["connected"] = connected
    devices = await discover_devices(user_id) if connected else []
    status["device_count"] = len(devices)
    return {"connection": status, "devices": devices}


@router.post("/device-action", dependencies=[Depends(require_daily_feature("smart_home"))])
async def request_home_assistant_action(
    req: DeviceActionRequest,
    user_id: str = Depends(get_current_user_id),
    tier: str = Depends(get_user_tier),
):
    from app.features.smart_home.device_controllers import (
        is_home_assistant_owner, connection_status,
    )
    if not is_home_assistant_owner(user_id):
        raise HTTPException(status_code=403, detail="HOME_ASSISTANT_OWNER_REQUIRED")
    if not connection_status(user_id)["configured"]:
        raise HTTPException(status_code=503, detail="HOME_ASSISTANT_NOT_CONFIGURED")

    payload = {
        "entity_id": req.entity_id,
        "service": req.service,
        "data": req.data,
    }
    from app.features.tools.tool_executor import tool_executor
    from app.features.tools.approval_service import ApprovalStoreUnavailable
    try:
        result = await tool_executor.execute(
            "device_control",
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
            user_id,
            tier,
        )
    except ApprovalStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="APPROVAL_STORE_UNAVAILABLE") from exc
    if isinstance(result, dict) and result.get("status") == "approval_required":
        return result
    if isinstance(result, dict) and result.get("status") in {"denied", "blocked"}:
        raise HTTPException(status_code=403, detail=result.get("reason", "DEVICE_ACTION_DENIED"))
    raise HTTPException(status_code=503, detail="DEVICE_ACTION_NOT_QUEUED")
