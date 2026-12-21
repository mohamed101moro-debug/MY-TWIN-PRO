"""Authentication dependencies with strict account lifecycle enforcement."""
import logging
from datetime import datetime, timezone
from typing import Optional, Dict, Any

from fastapi import Header, HTTPException, Depends

logger = logging.getLogger("auth_dependency")

try:
    from app.core.security import decode_access_token, extract_user_id, extract_tier, get_user_context
    SECURITY_AVAILABLE = True
except ImportError:
    SECURITY_AVAILABLE = False

try:
    from app.infrastructure.cache.cache_service import get as cache_get, set as cache_set
    CACHE_AVAILABLE = True
except ImportError:
    CACHE_AVAILABLE = False


def _bearer_token(authorization: Optional[str]) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Empty token")
    return token


async def get_current_user_id(
    authorization: Optional[str] = Header(None, alias="Authorization")
) -> str:
    token = _bearer_token(authorization)
    if SECURITY_AVAILABLE:
        try:
            payload = decode_access_token(token)
            if payload:
                user_id = extract_user_id(payload)
                if user_id:
                    await _require_active_profile(user_id)
                    return user_id
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("local token validation failed (%s)", type(exc).__name__)

    try:
        from app.infrastructure.database.supabase_client import get_db
        user_resp = get_db().auth.get_user(token)
        if user_resp and user_resp.user and user_resp.user.id:
            await _require_active_profile(user_resp.user.id)
            return user_resp.user.id
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Supabase auth validation failed (%s)", type(exc).__name__)
    raise HTTPException(status_code=401, detail="Invalid or expired token")


async def get_pending_deletion_user_id(
    authorization: Optional[str] = Header(None, alias="Authorization")
) -> str:
    """Allow only the narrowly scoped restore endpoint for a pending deletion.

    Unlike the normal dependency this always validates the bearer token with
    Supabase Auth, then checks the live profile state. It cannot be used to
    access ordinary application routes.
    """
    token = _bearer_token(authorization)
    try:
        from app.infrastructure.database.supabase_client import get_db
        db = get_db()
        user_resp = db.auth.get_user(token)
        user = getattr(user_resp, "user", None)
        user_id = getattr(user, "id", None)
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        result = (
            db.table("profiles")
            .select("status,deleted_at,deletion_started_at")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        row = (result.data or [None])[0]
        if not row or row.get("status") != "pending_deletion":
            raise HTTPException(status_code=403, detail="الحساب غير مؤهل للاستعادة")
        if row.get("deletion_started_at") is not None:
            raise HTTPException(status_code=409, detail="بدأت معالجة الحذف النهائي ولا يمكن استعادة الحساب")
        deleted_at = row.get("deleted_at")
        if not deleted_at:
            raise HTTPException(status_code=403, detail="موعد الحذف غير صالح")
        if isinstance(deleted_at, str):
            deleted_at = datetime.fromisoformat(deleted_at.replace("Z", "+00:00"))
        if deleted_at.tzinfo is None:
            deleted_at = deleted_at.replace(tzinfo=timezone.utc)
        if deleted_at <= datetime.now(timezone.utc):
            raise HTTPException(status_code=409, detail="انتهت مهلة الاستعادة")
        return str(user_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("pending deletion auth validation failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="تعذر التحقق من حالة الحساب")


async def _require_active_profile(user_id: str) -> None:
    try:
        from app.infrastructure.database.supabase_client import get_db
        result = (
            get_db().table("profiles")
            .select("status,deleted_at,deletion_started_at")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        row = (result.data or [None])[0]
        if not row:
            raise HTTPException(status_code=403, detail="الحساب غير مهيأ للاستخدام")
        if row.get("status") != "active" or row.get("deleted_at") or row.get("deletion_started_at"):
            raise HTTPException(status_code=403, detail="الحساب غير نشط")
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("active profile check failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="تعذر التحقق من حالة الحساب")


async def get_current_user(
    authorization: Optional[str] = Header(None, alias="Authorization")
) -> Dict[str, Any]:
    token = _bearer_token(authorization)
    if SECURITY_AVAILABLE:
        try:
            context = get_user_context(token)
            if context.get("authenticated") and context.get("user_id"):
                await _require_active_profile(context["user_id"])
                context["tier"] = await get_user_tier(context["user_id"])
                return context
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("local user context validation failed (%s)", type(exc).__name__)

    try:
        from app.infrastructure.database.supabase_client import get_db
        user_resp = get_db().auth.get_user(token)
        user = getattr(user_resp, "user", None)
        if user and user.id:
            await _require_active_profile(user.id)
            return {
                "authenticated": True,
                "user_id": user.id,
                "email": getattr(user, "email", ""),
                "tier": await get_user_tier(user.id),
                "role": getattr(user, "role", "authenticated"),
            }
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Supabase user context validation failed (%s)", type(exc).__name__)
    raise HTTPException(status_code=401, detail="Invalid or expired token")


async def get_user_tier(user_id: str = Depends(get_current_user_id)) -> str:
    try:
        from app.domain.billing.subscription_service import get_user_subscription
        subscription = await get_user_subscription(user_id)
        tier = subscription.get("tier", "free") if subscription.get("is_active") else "free"
        if tier not in {"free", "plus", "premium", "pro", "yearly"}:
            tier = "free"
        if CACHE_AVAILABLE:
            cache_set(f"tier:{user_id}", tier, 300)
        return tier
    except Exception as exc:
        logger.warning("Effective tier lookup failed closed (%s)", type(exc).__name__)
        return "free"


def require_tier(minimum_tier: str):
    async def tier_checker(user_tier: str = Depends(get_user_tier)) -> str:
        tier_levels = {"free": 0, "plus": 1, "premium": 2, "pro": 3, "yearly": 4}
        user_level = tier_levels.get(user_tier, 0)
        required_level = tier_levels.get(minimum_tier, 0)
        if user_level < required_level:
            raise HTTPException(status_code=403, detail=f"هذه الميزة تتطلب باقة {minimum_tier} على الأقل")
        return user_tier
    return tier_checker


logger.info("Authentication dependencies initialized")
