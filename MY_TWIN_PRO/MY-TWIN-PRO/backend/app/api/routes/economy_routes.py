"""Economy Routes v3 — تسعير استراتيجي + فلسفة التدرج العلائقي"""
import logging
import os
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException
from app.infrastructure.database.supabase_client import get_db
try:
    from app.api.dependencies.auth import get_current_user_id, get_user_tier
except Exception:
    from app.api.dependencies.auth import get_user_id as get_current_user_id
logger = logging.getLogger("economy_routes")
router = APIRouter(prefix="/api/economy", tags=["economy"])
try:
    from app.infrastructure.cache import get as cget, set as cset
except Exception:
    _mem = {}
    def cget(k): return _mem.get(k)
    def cset(k, v, ttl=0): _mem[k] = v
ADS_DAILY_MAX = 5
TRIAL_DAYS = 3

PRICING = [
    {
        "tier": "free",
        "price": 0,
        "period": "forever",
        "philosophy": "أعرفك",
        "features": [
            "15 رسالة/يوم",
            "تجربة أساسية بدون مكافآت إعلانية",
            "Energy محدود",
            "صوت عصبي مجاني (Edge TTS)",
            "ذاكرة أساسية (3 أيام)",
            "Inner Life أساسي",
            "Soul Observatory محدود"
        ],
        "gating": {
            "messages_per_day": 15,
            "memory_days": 3,
            "voice_provider": "edge-tts",
            "vision_enabled": False,
            "dreams_enabled": False,
            "coaching_enabled": False,
            "prediction_enabled": False,
            "proactive_enabled": False,
            "ads_in_chat": False,
            "priority_inference": False,
        }
    },
    {
        "tier": "plus",
        "price": 5.99,
        "period": "month",
        "philosophy": "أتذكرك",
        "features": [
            "بدون إعلانات داخل المحادثة",
            "50 رسالة/يوم",
            "Energy أكبر",
            "صوت عصبي مجاني",
            "ذاكرة أعمق (30 يوم)",
            "مكالمات صوتية",
            "تحليل أحلام أساسي",
            "مدرب حياة",
            "Rituals يومية",
            "Presence محسّنة"
        ],
        "gating": {
            "messages_per_day": 50,
            "memory_days": 30,
            "voice_provider": "edge-tts",
            "vision_enabled": False,
            "dreams_enabled": True,
            "coaching_enabled": True,
            "prediction_enabled": False,
            "proactive_enabled": False,
            "ads_in_chat": False,
            "priority_inference": False,
        }
    },
    {
        "tier": "premium",
        "price": 14.99,
        "period": "month",
        "philosophy": "أفهمك",
        "features": [
            "150 رسالة يومياً",
            "طاقة عالية",
            "صوت ElevenLabs عربي",
            "نسخ صوتي مصقول (STT polishing)",
            "رؤية مشتركة (Vision)",
            "تنبؤات سلوكية",
            "تحليل أحلام",
            "ذاكرة عميقة (90 يوم)",
            "تفاعل استباقي",
            "Inner Life متقدم"
        ],
        "gating": {
            "messages_per_day": 150,
            "memory_days": 90,
            "voice_provider": "elevenlabs",
            "vision_enabled": True,
            "dreams_enabled": True,
            "coaching_enabled": True,
            "prediction_enabled": True,
            "proactive_enabled": True,
            "ads_in_chat": False,
            "priority_inference": False,
        }
    },
    {
        "tier": "pro",
        "price": 110,
        "period": "6months",
        "philosophy": "أعيش معك",
        "features": [
            "كل مزايا Premium",
            "طاقة قصوى (Maximum Energy)",
            "ذاكرة سنة",
            "أولوية استدلال AI",
            "تنبؤات متقدمة",
            "استقلالية متقدمة",
            "إدراك حسي متقدم",
            "Inner Life عميق جدًا",
            "ميزات تجريبية مستقبلية",
            "500 رسالة يومياً"
        ],
        "gating": {
            "messages_per_day": 500,
            "memory_days": 365,
            "voice_provider": "elevenlabs",
            "vision_enabled": True,
            "dreams_enabled": True,
            "coaching_enabled": True,
            "prediction_enabled": True,
            "proactive_enabled": True,
            "ads_in_chat": False,
            "priority_inference": True,
        }
    },
    {
        "tier": "yearly",
        "price": 149.99,
        "period": "year",
        "philosophy": "Best Value",
        "equivalent_monthly": 12.50,
        "features": [
            "كل مزايا Premium",
            "سنة كاملة بسعر موسم",
            "خصم 16.6% (وفّر $29.89)",
            "ميزات مبكرة"
        ],
        "gating": {
            "messages_per_day": 9999,
            "memory_days": 999,
            "voice_provider": "elevenlabs",
            "vision_enabled": True,
            "dreams_enabled": True,
            "coaching_enabled": True,
            "prediction_enabled": True,
            "proactive_enabled": True,
            "ads_in_chat": False,
            "priority_inference": False,
        }
    },
]

@router.get("/pricing")
async def pricing():
    return {"catalog": PRICING}

@router.get("/overview")
async def overview(uid: str = Depends(get_current_user_id)):
    db = get_db(); tier = "free"; ref = ""; trial_expiry = None; trial_used = False
    try:
        p = db.table("profiles").select(
            "tier,referral_code,trial_used,trial_expires_at"
        ).eq("id", uid).single().execute()
        row = p.data or {}
        tier = row.get("tier") or "free"
        ref = row.get("referral_code") or ""
        trial_used = bool(row.get("trial_used"))
        trial_expiry = row.get("trial_expires_at")
        if trial_expiry:
            expires = datetime.fromisoformat(str(trial_expiry).replace("Z", "+00:00"))
            if expires <= datetime.now(timezone.utc) and tier == "premium":
                active_purchase = db.table("purchase_history").select("id").eq(
                    "user_id", uid
                ).eq("verification_status", "verified").gt(
                    "expires_at", datetime.now(timezone.utc).isoformat()
                ).limit(1).execute()
                if not active_purchase.data:
                    db.table("profiles").update({"tier": "free"}).eq("id", uid).eq("trial_used", True).execute()
                    tier = "free"
    except Exception as exc:
        logger.warning("Persistent trial status unavailable (%s)", type(exc).__name__)
    today = datetime.now(timezone.utc).date().isoformat(); used = 0; ads = 0
    try:
        usage = db.table("daily_usage").select("usage_type,count").eq("user_id", uid).eq("date", today).execute()
        for row in (usage.data or []):
            if row.get("usage_type") == "messages": used = int(row.get("count") or 0)
            elif row.get("usage_type") == "ads": ads = int(row.get("count") or 0)
    except Exception as exc:
        logger.warning("Daily usage read failed (%s)", type(exc).__name__)
    current_tier = next((t for t in PRICING if t["tier"] == tier), PRICING[0])
    return {
        "tier": tier,
        "referral_code": ref,
        "used_today": used,
        "ads_today": ads,
        "ads_max": ADS_DAILY_MAX,
        "ads_enabled": False,
        "billing_enabled": _billing_ready(),
        "trial_active": bool(trial_expiry and datetime.fromisoformat(str(trial_expiry).replace("Z", "+00:00")) > datetime.now(timezone.utc) and tier == "premium"),
        "trial_used": trial_used,
        "catalog": PRICING,
        "current_tier": current_tier,
        "gating": current_tier["gating"],
    }

def _billing_ready() -> bool:
    try:
        from app.domain.billing.play_verifier import is_google_play_configured
        return is_google_play_configured()
    except Exception:
        return False


async def _energy_snapshot(uid: str, tier: str) -> dict:
    from app.engine.energy.twin_energy_engine import twin_energy_engine
    from app.domain.services.limits_service import get_usage_summary
    state = await twin_energy_engine.get_energy_state(uid, tier, bond_level=50)
    usage = get_usage_summary(uid, tier)
    return {
        "energy_state": state,
        "messages_remaining": int((usage.get("messages") or {}).get("remaining", 0)),
    }


@router.get("/balance")
async def economy_balance(
    uid: str = Depends(get_current_user_id),
    tier: str = Depends(get_user_tier),
):
    snapshot = await _energy_snapshot(uid, tier)
    state = snapshot["energy_state"]
    return {
        "energy": {
            "level": state.get("energy", 0.5),
            "mood": state.get("recommendation", "steady"),
            "living_message": state.get("energy_tip", ""),
        },
        "subscription": {
            "tier": tier,
            "messages_remaining": snapshot["messages_remaining"],
        },
        "ads": None,
        "ads_enabled": False,
        "billing_enabled": bool(os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON")),
        "rest_options": [],
    }


@router.get("/energy/status")
async def energy_status(
    uid: str = Depends(get_current_user_id),
    tier: str = Depends(get_user_tier),
):
    snapshot = await _energy_snapshot(uid, tier)
    state = snapshot["energy_state"]
    return {
        "energy": state.get("energy", 0.5),
        "recommendation": state.get("energy_tip", ""),
        "mood": state.get("recommendation", "steady"),
        "needs_rest": state.get("needs_rest", False),
    }


@router.post("/rest")
async def rest_energy(uid: str = Depends(get_current_user_id)):
    cooldown_key = "energy_rest:" + uid
    if cget(cooldown_key):
        raise HTTPException(429, "REST_COOLDOWN_ACTIVE")
    try:
        from app.engine.energy.twin_energy_engine import twin_energy_engine
        state = await twin_energy_engine.restore_energy(uid, amount=0.10, source="rest")
        cset(cooldown_key, True, 1800)
        return {
            "success": True,
            "energy": state.get("energy", 0.5),
            "living_message": "استراحة قصيرة أعادت جزءًا من طاقتك. يمكنك العودة للحوار.",
            "cooldown_seconds": 1800,
        }
    except Exception as exc:
        logger.error("Energy rest failed (%s)", type(exc).__name__)
        raise HTTPException(503, "ENERGY_REST_UNAVAILABLE") from exc


@router.post("/ad-reward")
async def ad_reward(uid: str = Depends(get_current_user_id)):
    # Client callbacks are not proof of an ad impression. Keep rewards disabled
    # until Google AdMob SSV signature verification is implemented server-side.
    raise HTTPException(503, "AD_REWARD_VERIFICATION_NOT_CONFIGURED")


@router.post("/trial/start")
async def trial_start(uid: str = Depends(get_current_user_id)):
    db = get_db()
    try:
        profile = db.table("profiles").select(
            "trial_used,trial_started_at"
        ).eq("id", uid).single().execute()
        row = profile.data or {}
        if not row:
            raise HTTPException(404, "PROFILE_NOT_FOUND")
        if row.get("trial_used") or row.get("trial_started_at"):
            raise HTTPException(409, "TRIAL_ALREADY_USED")
        current_profile = db.table("profiles").select("tier").eq("id", uid).single().execute()
        if (current_profile.data or {}).get("tier", "free") != "free":
            raise HTTPException(409, "TRIAL_REQUIRES_FREE_TIER")

        started_at = datetime.now(timezone.utc)
        expires_at = started_at + timedelta(days=TRIAL_DAYS)
        updated = db.table("profiles").update({
            "tier": "premium",
            "trial_used": True,
            "trial_started_at": started_at.isoformat(),
            "trial_expires_at": expires_at.isoformat(),
            "subscription_expires": expires_at.isoformat(),
            "subscription_id": f"trial_{uid[:8]}",
        }).eq("id", uid).eq("trial_used", False).select("id").execute()
        if not updated.data:
            raise HTTPException(409, "TRIAL_ALREADY_USED")
        try:
            from app.features.economy.tier_gate import _CACHE as tier_gate_cache
            tier_gate_cache.pop(uid, None)
        except Exception:
            pass
        return {"success": True, "expires_at": expires_at.isoformat()}
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Trial activation failed (%s)", type(exc).__name__)
        raise HTTPException(503, "TRIAL_STORE_UNAVAILABLE") from exc


@router.post("/purchase/record")
async def purchase_record(body: dict, uid: str = Depends(get_current_user_id)):
    sku = str(body.get("sku") or "")
    token = str(body.get("token") or "")
    if not sku or not token or token.startswith("sandbox"):
        raise HTTPException(402, "PURCHASE_NOT_VERIFIED")
    # The product ID determines the tier after server-side verification.
    from app.api.routes.billing import PurchaseRequest, verify_purchase
    return await verify_purchase(
        PurchaseRequest(product_id=sku, purchase_token=token),
        uid,
    )


@router.post("/push-token")
async def push_token(body: dict, uid: str = Depends(get_current_user_id)):
    token = str(body.get("token") or "").strip()
    if not token:
        raise HTTPException(400, "no token")
    try:
        result = get_db().table("profiles").update({
            "push_token": token,
            "device_platform": str(body.get("platform") or "android"),
            "push_token_updated_at": datetime.now(timezone.utc).isoformat(),
        }).eq("id", uid).select("id").execute()
        if not result.data:
            raise HTTPException(404, "PROFILE_NOT_FOUND")
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Push token persistence failed (%s)", type(exc).__name__)
        raise HTTPException(503, "PUSH_TOKEN_STORE_UNAVAILABLE") from exc
    return {"success": True}
