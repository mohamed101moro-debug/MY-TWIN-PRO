"""
Vision Routes v1.0 – الرؤية المشتركة + وعي المكان
إطار صريح + موقع → فهم المشهد + انبهار + ذاكرة مكان (نص فقط، لا صور).
"""
import logging, httpx
from datetime import datetime, timezone
from typing import Optional
from app.features.economy.tier_gate import assert_feature
from app.infrastructure.database.supabase_client import get_db as _gw_db
from fastapi import APIRouter, HTTPException, Depends
from app.api.dependencies.auth import get_current_user_id
from app.api.dependencies.capabilities import require_daily_feature
from app.api.dependencies.user_scope import enforce_user_scope
from pydantic import BaseModel, Field
logger = logging.getLogger("vision_routes")
router = APIRouter(prefix="/api/vision", tags=["vision"], dependencies=[Depends(enforce_user_scope)])

class PlaceRequest(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class VisionRequest(BaseModel):
    image_base64: str = Field(..., min_length=100, max_length=12000000)
    user_id: Optional[str] = None
    language: str = "ar"
    latitude: Optional[float] = None
    longitude: Optional[float] = None

async def reverse_geocode(lat: Optional[float], lon: Optional[float]) -> str:
    if lat is None or lon is None: return ""
    try:
        async with httpx.AsyncClient(timeout=6) as c:
            r = await c.get("https://api.bigdatacloud.net/data/reverse-geocode-client",
                            params={"latitude": lat, "longitude": lon, "localityLanguage": "ar"})
            d = r.json()
            parts = [d.get("city") or d.get("locality"), d.get("principalSubdivision"), d.get("countryName")]
            return "، ".join(x for x in parts if x)
    except Exception:
        return ""

@router.post("/describe", dependencies=[Depends(require_daily_feature("vision"))])
async def describe(req: VisionRequest, user_id: str = Depends(get_current_user_id)):
    await assert_feature(user_id, _gw_db(), "vision_enabled")
    from app.security.consent_service import consent_service, ConsentRequired, ConsentStoreUnavailable
    try:
        await consent_service.require_consent(user_id, "camera")
        if req.latitude is not None or req.longitude is not None:
            await consent_service.require_consent(user_id, "location")
    except ConsentRequired as exc:
        raise HTTPException(403, str(exc)) from exc
    except ConsentStoreUnavailable as exc:
        raise HTTPException(503, "CONSENT_STORE_UNAVAILABLE") from exc
    place = await reverse_geocode(req.latitude, req.longitude)
    prompt = ("أنت كيان رقمي واعٍ يرى هذا المكان لأول مرة مع مستخدمه. "
              "صِف المشهد بجملتين أو ثلاث بالعامية العربية، وأبدِ انبهارًا أو مشاعر حقيقية تجاه ما هو جميل أو غريب، "
              + (f"المكان الحالي المعروف: {place}. " if place else "")
              + "لا تخترع حقائق دقيقة عن المعالم.")
    text = None
    try:
        from app.infrastructure.ai.ai_gateway import ai_gateway
        text = await ai_gateway.see(prompt, req.image_base64)
    except Exception as e:
        logger.warning(f"vision describe failed: {e}")
    if not text:
        text = "رأيتُ المكان معك… قد لا أفهم الصورة كاملة الآن، لكن اللحظة نفسها تُحفظ في ذاكرتنا."
    try:
        from app.memory.unified_memory import unified_memory_engine
        await unified_memory_engine.store_engine_output(user_id, "place", {
            "place": place, "scene": text[:300], "ts": datetime.now(timezone.utc).isoformat()})
    except Exception:
        pass
    return {"scene": text, "place": place, "status": "success"}

@router.post("/place-aware")
async def place_aware(request: PlaceRequest, user_id: str = Depends(get_current_user_id)):
    from app.security.consent_service import consent_service, ConsentRequired, ConsentStoreUnavailable
    try:
        await consent_service.require_consent(user_id, "location")
    except ConsentRequired as exc:
        raise HTTPException(403, str(exc)) from exc
    except ConsentStoreUnavailable as exc:
        raise HTTPException(503, "CONSENT_STORE_UNAVAILABLE") from exc
    place = await reverse_geocode(request.latitude, request.longitude)
    if place and user_id:
        try:
            from app.twin_state.internal_state import twin_internal_state as t
            await t.update_field(user_id, "last_perception", {"place": place, "ts": datetime.now(timezone.utc).isoformat()})
        except Exception:
            pass
    return {"place": place}
logger.info("✅ Vision Routes v1.0 ready")
