"""لقطات الحضور من الجسد إلى العقل — v2 بمكان ورؤية وإحداثيات."""
import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from typing import Optional
from app.api.dependencies.auth import get_current_user_id
logger = logging.getLogger("perception_snapshot")
router = APIRouter(prefix="/api/perception", tags=["perception"])
class SnapshotBody(BaseModel):
    steps: int = Field(default=0, ge=0)
    battery: Optional[int] = Field(default=None, ge=0, le=100)
    walking: bool = False
    night: bool = False
    # Missing audio is not evidence of microphone use or consent.
    audio_level: Optional[float] = Field(default=None, ge=0, le=1)
    face_detected: bool = False
    weather: str = Field(default="unknown", max_length=80)
    calendar_next_title: Optional[str] = Field(default=None, max_length=200)
    calendar_next_min: Optional[int] = Field(default=None, ge=0)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    place: Optional[str] = Field(default=None, max_length=200)
    vision_summary: Optional[str] = Field(default=None, max_length=1000)
@router.post("/snapshot")
async def snapshot(body: SnapshotBody, user_id: str = Depends(get_current_user_id)):
    from fastapi import HTTPException
    from app.security.consent_service import consent_service, ConsentRequired, ConsentStoreUnavailable
    if (body.latitude is None) != (body.longitude is None):
        raise HTTPException(status_code=422, detail="latitude_and_longitude_must_be_provided_together")
    required_scopes = set()
    if body.face_detected or body.vision_summary:
        required_scopes.add("camera")
    if body.audio_level is not None:
        required_scopes.add("microphone")
    if body.latitude is not None or body.longitude is not None or body.place:
        required_scopes.add("location")
    if body.calendar_next_title or body.calendar_next_min is not None:
        required_scopes.add("calendar")
    if body.steps > 0 or body.walking:
        required_scopes.add("activity")
    try:
        for scope in sorted(required_scopes):
            await consent_service.require_consent(user_id, scope)
    except ConsentRequired as exc:
        raise HTTPException(403, str(exc)) from exc
    except ConsentStoreUnavailable as exc:
        raise HTTPException(503, "CONSENT_STORE_UNAVAILABLE") from exc
    data = {**body.model_dump(), "ts": datetime.now(timezone.utc).isoformat()}
    if data.get("latitude") is not None and not data.get("place"):
        try:
            from app.api.routes.vision_routes import reverse_geocode
            data["place"] = await reverse_geocode(data["latitude"], data["longitude"])
        except Exception: pass
    try:
        from app.twin_state.internal_state import twin_internal_state as t
        await t.update_field(user_id, "last_perception", data)
    except Exception as e: logger.debug(f"snapshot store: {e}")
    return {"status": "ok"}
