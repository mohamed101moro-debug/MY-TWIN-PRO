"""
Profile & Mood Routes v3.0 – متكاملة مع TCMA
=================================================
- الملف الشخصي (محدث من TCMA)
- المزاج (من الذاكرة العاطفية)
- تحديثات فورية للهوية والعلاقات
"""
import hashlib
import logging
import secrets
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime, timezone
from app.api.dependencies.auth import get_current_user_id
from app.infrastructure.database.supabase_client import get_db, get_service_role_db

logger = logging.getLogger("profile_routes")
router = APIRouter(prefix="/api/profile", tags=["profile"])

class UpdateProfileBody(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    twin_name: Optional[str] = None
    twin_gender: Optional[str] = None
    lang: Optional[str] = None

class MoodBody(BaseModel):
    mood: str = Field(...)

@router.post("/telegram/link-code")
async def create_telegram_link_code(user_id: str = Depends(get_current_user_id)):
    """Issue a short-lived, single-use code for linking the authenticated account to Telegram."""
    code = secrets.token_urlsafe(24)
    code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    expires_at = now + __import__("datetime").timedelta(minutes=10)
    try:
        db = get_service_role_db()
        db.table("telegram_link_codes").delete().eq("user_id", user_id).is_("consumed_at", "null").execute()
        result = (
            db.table("telegram_link_codes")
            .insert({
                "user_id": user_id,
                "code_hash": code_hash,
                "expires_at": expires_at.isoformat(),
            })
            .select("id,expires_at")
            .single()
            .execute()
        )
        if not getattr(result, "data", None):
            raise RuntimeError("telegram_link_code_not_persisted")
        return {
            "code": code,
            "telegram_command": f"/link {code}",
            "expires_at": result.data.get("expires_at") or expires_at.isoformat(),
            "expires_in_seconds": 600,
        }
    except Exception as exc:
        logger.error("Telegram link code creation failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="تعذر إنشاء رمز الربط الآن") from exc


@router.get("/telegram/link-status")
async def get_telegram_link_status(user_id: str = Depends(get_current_user_id)):
    """Return link state without disclosing the Telegram chat identifier."""
    try:
        result = (
            get_service_role_db()
            .table("profiles")
            .select("telegram_chat_id")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        row = (result.data or [None])[0]
        if row is None:
            raise HTTPException(status_code=404, detail="الملف الشخصي غير موجود")
        return {"linked": bool(row.get("telegram_chat_id"))}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Telegram link status lookup failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="تعذر التحقق من حالة الربط") from exc

@router.get("/")
async def get_profile(user_id: str = Depends(get_current_user_id)):
    """جلب الملف الشخصي محدثاً من TCMA"""
    db = get_db()
    profile = {}
    try:
        r = db.table("profiles").select(
            "id,email,full_name,twin_name,twin_gender,twin_style,lang,"
            "voice_personality,country_code,birthday,gender,phone,referral_code,"
            "onboarded,onboarded_at,tier,attachment_style,journey_phase,"
            "created_at,updated_at,last_active"
        ).eq("id", user_id).single().execute()
        if r.data:
            profile = r.data
    except: pass

    # إثراء من TCMA
    try:
        from app.memory.identity.identity_model import get_identity
        identity = await get_identity(user_id)
        if identity:
            profile["tcma_traits"] = identity.get("traits", [])
    except: pass

    try:
        from app.memory.emotional.emotional_memory import get_emotional_patterns
        patterns = await get_emotional_patterns(user_id, days=7)
        profile["current_mood"] = patterns.get("dominant_emotion", "neutral")
    except: pass

    return profile or {}

@router.put("/")
async def update_profile(body: UpdateProfileBody, user_id: str = Depends(get_current_user_id)):
    """تحديث الملف الشخصي"""
    db = get_db()
    update_data = {k: v for k, v in body.dict().items() if v is not None}
    if update_data:
        update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
        db.table("profiles").update(update_data).eq("id", user_id).execute()
    return {"status": "ok"}

@router.get("/moods")
async def get_moods(user_id: str = Depends(get_current_user_id)):
    """جلب سجل المزاج من TCMA"""
    try:
        from app.memory.emotional.emotional_memory import get_emotional_patterns
        patterns = await get_emotional_patterns(user_id, days=30)
        return {
            "dominant": patterns.get("dominant_emotion", "neutral"),
            "distribution": patterns.get("emotion_distribution", {}),
            "patterns": patterns.get("patterns", []),
            "recommendation": patterns.get("recommendation", ""),
        }
    except: return {"dominant": "neutral", "distribution": {}}

@router.post("/moods")
async def add_mood(body: MoodBody, user_id: str = Depends(get_current_user_id)):
    """تسجيل مزاج (يُخزن في TCMA مباشرة)"""
    mood_map = {
        "joy": 0.8, "neutral": 0.2, "sadness": -0.5, "anger": -0.5,
        "fear": -0.4, "love": 0.8, "tired": -0.3,
    }
    valence = mood_map.get(body.mood, 0.0)
    try:
        from app.memory.emotional.emotional_memory import store_emotional_memory
        await store_emotional_memory(
            user_id=user_id, expressed_text=f"مزاجي: {body.mood}",
            detected_emotion={"primary": body.mood, "intensity": 0.7, "valence": valence},
            trigger="manual_mood"
        )
        return {"status": "ok", "mood": body.mood}
    except Exception as e:
        raise HTTPException(500, str(e))

logger.info("✅ Profile Routes v3.0 initialized")
