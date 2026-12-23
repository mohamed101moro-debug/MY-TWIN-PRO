from fastapi import APIRouter, Depends, Query, HTTPException
from pydantic import BaseModel
from datetime import datetime, timezone
from app.api.dependencies.auth import get_current_user_id
from app.api.dependencies.user_scope import enforce_user_scope
from app.infrastructure.database.supabase_client import get_db
import random, string, logging

logger = logging.getLogger("referral")
router = APIRouter(prefix="/api/referral", tags=["referral"], dependencies=[Depends(enforce_user_scope)])


class ReferralRequest(BaseModel):
    user_id: str | None = None


@router.post("/generate")
async def generate(
    req: ReferralRequest,
    user_id: str = Depends(get_current_user_id),
):
    db = get_db()
    try:
        existing = db.table("referral_codes").select("code").eq(
            "user_id", user_id
        ).limit(1).execute()
        if existing.data:
            code = existing.data[0]["code"]
        else:
            code = "TWIN-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
            inserted = db.table("referral_codes").insert({
                "user_id": user_id,
                "code": code,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }).select("code").execute()
            if not inserted.data:
                raise RuntimeError("referral_insert_empty")
        db.table("profiles").update({"referral_code": code}).eq("id", user_id).execute()
        return {"code": code}
    except Exception as exc:
        logger.warning("Referral code persistence failed (%s)", type(exc).__name__)
        raise HTTPException(503, "REFERRAL_STORE_UNAVAILABLE") from exc


@router.post("/use")
async def use_referral_code(
    user_id: str = Depends(get_current_user_id),
    code: str = Query(..., min_length=3, max_length=32),
):
    db = get_db()
    try:
        result = db.rpc("redeem_referral", {
            "p_referred_user_id": user_id,
            "p_code": code,
        }).execute()
        payload = result.data
        if isinstance(payload, list):
            payload = payload[0] if payload else None
        if not isinstance(payload, dict):
            raise RuntimeError("referral_rpc_response_invalid")
        if not payload.get("success"):
            reason = payload.get("reason")
            if reason == "invalid_code":
                raise HTTPException(404, "الكود غير صالح")
            if reason == "self_referral":
                raise HTTPException(400, "لا يمكن استخدام كود الإحالة الخاص بك")
            if reason == "already_redeemed":
                raise HTTPException(409, "تم استخدام كود إحالة لهذا الحساب بالفعل")
            raise HTTPException(409, "تعذر تفعيل كود الإحالة")
        return {
            "success": True,
            "points_granted": payload.get("points_granted", 0),
            "messages_granted": payload.get("messages_granted", 0),
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Referral use failed (%s)", type(exc).__name__)
        raise HTTPException(503, "REFERRAL_REDEMPTION_FAILED") from exc


@router.get("/rewards")
async def get_rewards(user_id: str = Depends(get_current_user_id)):
    db = get_db()
    try:
        rewards = db.table("referral_rewards").select("*").eq(
            "user_id", user_id
        ).order("created_at", desc=True).limit(20).execute()
        return {"rewards": rewards.data or []}
    except Exception as exc:
        raise HTTPException(503, "REFERRAL_STORE_UNAVAILABLE") from exc


@router.get("/stats")
async def get_stats(user_id: str = Depends(get_current_user_id)):
    db = get_db()
    code = None
    points = 0
    referrals = 0
    rewards = []
    try:
        result = db.table("referral_codes").select("code").eq(
            "user_id", user_id
        ).order("created_at", desc=True).limit(1).execute()
        if result.data:
            code = result.data[0]["code"]
        reward_result = db.table("referral_rewards").select("*").eq(
            "user_id", user_id
        ).order("created_at", desc=True).limit(20).execute()
        rewards = reward_result.data or []
        points = sum(item.get("amount", 0) for item in rewards if item.get("type") == "points")
        referrals = len([
            item for item in rewards
            if "إحالة" in (item.get("description") or "")
        ])
    except Exception as exc:
        raise HTTPException(503, "REFERRAL_STORE_UNAVAILABLE") from exc
    return {
        "code": code, "points": points, "referrals": referrals,
        "rewards": rewards, "soul_points_earned": points,
    }


logger.info("Referral routes initialized with authenticated ownership")
