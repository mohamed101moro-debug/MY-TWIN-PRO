"""Push Routes v5 — explicit opt-in and canonical Expo delivery."""
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.dependencies.auth import get_current_user_id
from app.api.dependencies.capabilities import require_daily_feature, require_feature_flag
from app.infrastructure.database.supabase_client import get_db

logger = logging.getLogger("push_routes")
router = APIRouter(prefix="/api/push", tags=["push"])


class PushTokenBody(BaseModel):
    token: str = Field(..., min_length=20)
    platform: str = Field("android")


class PushSettingsBody(BaseModel):
    enabled: bool = False
    sound_enabled: bool = True
    vibration_enabled: bool = True
    proactive_enabled: bool = False
    categories: Optional[List[str]] = None


DEFAULT_PUSH_SETTINGS = {
    "enabled": False,
    "sound_enabled": True,
    "vibration_enabled": True,
    "proactive_enabled": False,
    "categories": ["general"],
}


@router.put("/token")
async def update_push_token(body: PushTokenBody, user_id: str = Depends(get_current_user_id)):
    from app.infrastructure.push.registration import register_expo_push_token
    try:
        register_expo_push_token(get_db(), user_id, body.token, body.platform)
        return {"status": "ok"}
    except ValueError:
        raise HTTPException(400, "INVALID_EXPO_PUSH_TOKEN")
    except LookupError:
        raise HTTPException(404, "PROFILE_NOT_FOUND")
    except Exception as exc:
        logger.warning("Push token persistence failed (%s)", type(exc).__name__)
        raise HTTPException(503, "PUSH_TOKEN_STORE_UNAVAILABLE") from exc


@router.get("/settings")
async def get_push_settings(user_id: str = Depends(get_current_user_id)):
    try:
        result = get_db().table("profiles").select("push_token,device_platform,push_settings").eq("id", user_id).limit(1).execute()
        profile = result.data[0] if result.data else {}
        stored = profile.get("push_settings") or {}
        settings = {**DEFAULT_PUSH_SETTINGS, **(stored if isinstance(stored, dict) else {})}
        return {
            "token_registered": bool(profile.get("push_token")),
            "platform": profile.get("device_platform"),
            "settings": settings,
        }
    except Exception as exc:
        logger.warning("Push settings read failed (%s)", type(exc).__name__)
        raise HTTPException(503, "PUSH_SETTINGS_UNAVAILABLE") from exc


@router.put("/settings")
async def update_push_settings(body: PushSettingsBody, user_id: str = Depends(get_current_user_id)):
    try:
        db = get_db()
        result = db.table("profiles").select("push_settings").eq("id", user_id).limit(1).execute()
        if not result.data:
            raise HTTPException(404, "PROFILE_NOT_FOUND")
        stored = result.data[0].get("push_settings") or {}
        current = stored if isinstance(stored, dict) else {}
        settings = {**DEFAULT_PUSH_SETTINGS, **current, **body.model_dump(exclude_unset=True)}
        updated = db.table("profiles").update({"push_settings": settings}).eq("id", user_id).select("id").execute()
        if not updated.data:
            raise HTTPException(404, "PROFILE_NOT_FOUND")
        return {"status": "ok", "settings": settings}
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Push settings update failed (%s)", type(exc).__name__)
        raise HTTPException(503, "PUSH_SETTINGS_STORE_UNAVAILABLE") from exc


@router.post("/send-proactive", dependencies=[Depends(require_feature_flag("proactive_enabled")), Depends(require_daily_feature("proactive"))])
async def send_proactive_notification(user_id: str = Depends(get_current_user_id)):
    result = get_db().table("profiles").select("push_token,push_settings").eq("id", user_id).limit(1).execute()
    profile = result.data[0] if result.data else None
    if not profile or not profile.get("push_token"):
        raise HTTPException(400, "PUSH_DEVICE_NOT_REGISTERED")
    settings = profile.get("push_settings") or {}
    if not isinstance(settings, dict) or settings.get("enabled") is not True or settings.get("proactive_enabled") is not True:
        raise HTTPException(403, "PROACTIVE_NOTIFICATIONS_NOT_ENABLED")
    from app.infrastructure.push.expo_push import send_push
    ok = await send_push(profile["push_token"], "توأمك", "أنا هنا. هل تريد الحديث قليلًا؟ 💜", {"type": "proactive", "feature": "manual_check_in"})
    return {"status": "sent" if ok else "failed"}
