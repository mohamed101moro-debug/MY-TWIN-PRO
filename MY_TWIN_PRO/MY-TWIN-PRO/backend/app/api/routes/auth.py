"""Auth routes with profile preservation and rotating Supabase refresh tokens."""
import logging
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends
from app.api.dependencies.auth import get_current_user_id
from pydantic import BaseModel
from app.infrastructure.database.supabase_client import get_db, get_service_role_db
logger = logging.getLogger("auth")
router = APIRouter(prefix="/api/auth", tags=["auth"])

class LoginBody(BaseModel):
    email: str
    password: str
class SignupBody(BaseModel):
    email: str
    password: str
    twin_name: Optional[str] = "توأمي"
    lang: Optional[str] = "ar"
class ForgotBody(BaseModel):
    email: str

class RefreshBody(BaseModel):
    refresh_token: str

def _now(): return datetime.now(timezone.utc).isoformat()

def _profile_payload(user_id, email, twin_name, lang):
    return {"id": user_id, "email": email, "full_name": email.split('@')[0],
            "twin_name": twin_name or email.split('@')[0], "lang": lang or "ar",
            "tier": "free", "twin_energy": 100, "onboarded": False,
            "last_active": _now(), "updated_at": _now()}

def _ensure_profile_best_effort(service_db, token, user_id, email, twin_name, lang):
    """Create a profile only when absent; never overwrite a returning user's state."""
    if service_db is None:
        return False
    try:
        existing = service_db.table("profiles").select("id").eq("id", user_id).limit(1).execute()
        if existing.data:
            return True
        service_db.table("profiles").insert(
            _profile_payload(user_id, email, twin_name, lang)
        ).execute()
        confirmed = service_db.table("profiles").select("id").eq("id", user_id).limit(1).execute()
        return bool(confirmed.data)
    except Exception as exc:
        # A concurrent signup/login may have created the same row; verify before failing.
        try:
            confirmed = service_db.table("profiles").select("id").eq("id", user_id).limit(1).execute()
            if confirmed.data:
                return True
        except Exception:
            pass
        logger.error("profile initialization failed (%s)", type(exc).__name__)
        return False

def _profile_onboarded(service_db, user_id):
    try:
        result = service_db.table("profiles").select("onboarded").eq("id", user_id).limit(1).execute()
        return bool(result.data[0].get("onboarded", False)) if result.data else False
    except Exception:
        return False

@router.post("/signup")
async def signup(body: SignupBody):
    db = get_db(); service_db = get_service_role_db()
    email = body.email.strip().lower()
    result = None
    try:
        result = db.auth.sign_up({"email": email, "password": body.password})
    except Exception as e:
        if "already registered" not in str(e).lower() and "exists" not in str(e).lower():
            raise HTTPException(400, "تعذر إنشاء الحساب. تحقق من البريد وكلمة المرور.")
    user_id = result.user.id if (result and result.user) else None
    session = result.session if result else None
    # Email confirmation is owned by Supabase Auth. Never confirm users
    # administratively from an application signup request.
    if not session:
        try:
            lr = db.auth.sign_in_with_password({"email": email, "password": body.password})
            session = lr.session
            user_id = user_id or (lr.user.id if lr.user else None)
        except Exception:
            session = None
    if not user_id:
        raise HTTPException(400, "هذا البريد مسجل بالفعل — استخدم تسجيل الدخول.")
    if not _ensure_profile_best_effort(service_db, session.access_token if session else None, user_id, email, body.twin_name, body.lang):
        raise HTTPException(503, "تعذر تجهيز ملف الحساب. حاول مرة أخرى.")
    if not session:
        return {"status": "pending", "requires_email_confirmation": True, "user_id": user_id, "token": None}
    logger.info(f"signup ok: {email}")
    return {"token": session.access_token, "refresh_token": session.refresh_token, "user_id": user_id, "onboarded": _profile_onboarded(service_db, user_id)}

@router.post("/login")
async def login(body: LoginBody):
    db = get_db(); service_db = get_service_role_db()
    email = body.email.strip().lower()
    try:
        lr = db.auth.sign_in_with_password({"email": email, "password": body.password})
    except Exception:
        raise HTTPException(400, "بيانات الدخول غير صحيحة.")
    if not lr.session or not lr.user:
        raise HTTPException(400, "بيانات الدخول غير صحيحة.")
    if not _ensure_profile_best_effort(service_db, lr.session.access_token, lr.user.id, email, None, None):
        raise HTTPException(503, "تعذر تجهيز ملف الحساب. حاول مرة أخرى.")
    return {"token": lr.session.access_token, "refresh_token": lr.session.refresh_token, "user_id": lr.user.id, "onboarded": _profile_onboarded(service_db, lr.user.id)}

@router.post("/refresh")
async def refresh_session(body: RefreshBody):
    try:
        result = get_db().auth.refresh_session(body.refresh_token)
        if not result.session or not result.user:
            raise HTTPException(401, "SESSION_REFRESH_FAILED")
        return {"token": result.session.access_token, "refresh_token": result.session.refresh_token, "user_id": result.user.id}
    except HTTPException:
        raise
    except Exception as exc:
        logger.info("Session refresh rejected (%s)", type(exc).__name__)
        raise HTTPException(401, "SESSION_REFRESH_FAILED") from exc


@router.post("/forgot-password")
async def forgot_password(body: ForgotBody):
    try:
        get_db().auth.reset_password_for_email(body.email.strip(), {"redirect_to": "mytwin://reset"})
    except Exception as e:
        logger.warning(f"forgot-password skipped: {e}")
    return {"success": True, "message": "إن كان البريد مسجلًا فستصلك رسالة الاستعادة."}

@router.get("/verify-token")
async def verify_token(user_id: str = Depends(get_current_user_id)):
    return {"valid": True, "user_id": user_id}

@router.post("/google")
async def google():
    raise HTTPException(501, "تسجيل الدخول عبر Google قريبًا — استخدم البريد حاليًا.")
