"""Authentication routes with explicit email-confirmation and account-state handling."""
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Response
from pydantic import BaseModel

from app.api.dependencies.auth import get_current_user_id, get_pending_deletion_user_id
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


def _now():
    return datetime.now(timezone.utc).isoformat()


def _profile_payload(user_id, email, twin_name, lang):
    return {
        "id": user_id,
        "email": email,
        "full_name": email.split("@")[0],
        "twin_name": twin_name or email.split("@")[0],
        "lang": lang or "ar",
        "tier": "free",
        "twin_energy": 100,
        "onboarded": False,
        "last_active": _now(),
        "updated_at": _now(),
        "status": "active",
        "deleted_at": None,
        "deletion_started_at": None,
    }


def _ensure_profile_best_effort(service_db, user_id, email, twin_name, lang):
    """Create a profile only if absent; never reset an existing account's state."""
    if service_db is None:
        return False
    try:
        existing = (
            service_db.table("profiles")
            .select("id")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        if existing.data:
            return True
        service_db.table("profiles").insert(
            _profile_payload(user_id, email, twin_name, lang)
        ).execute()
        confirmed = (
            service_db.table("profiles")
            .select("id")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        return bool(confirmed.data)
    except Exception as exc:
        try:
            confirmed = (
                service_db.table("profiles")
                .select("id")
                .eq("id", user_id)
                .limit(1)
                .execute()
            )
            if confirmed.data:
                return True
        except Exception:
            pass
        logger.error("profile initialization failed (%s)", type(exc).__name__)
        return False


def _get_profile_state(service_db, user_id):
    try:
        result = (
            service_db.table("profiles")
            .select("onboarded,status,deleted_at,deletion_started_at")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        return (result.data or [None])[0]
    except Exception as exc:
        logger.error("profile state lookup failed (%s)", type(exc).__name__)
        return None


def _profile_onboarded(service_db, user_id):
    row = _get_profile_state(service_db, user_id)
    return bool(row and row.get("onboarded", False))


def _login_profile_status(row):
    if not row:
        raise HTTPException(status_code=503, detail="تعذر التحقق من حالة الحساب")
    status = row.get("status")
    if status == "active" and not row.get("deleted_at") and not row.get("deletion_started_at"):
        return "active"
    if status == "pending_deletion" and row.get("deleted_at") and not row.get("deletion_started_at"):
        due = row["deleted_at"]
        if isinstance(due, str):
            due = datetime.fromisoformat(due.replace("Z", "+00:00"))
        if due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        if due > datetime.now(timezone.utc):
            return "pending_deletion"
    raise HTTPException(status_code=403, detail="الحساب غير نشط أو بدأت معالجته النهائية")


@router.post("/signup")
async def signup(body: SignupBody, response: Response):
    db = get_db()
    service_db = get_service_role_db()
    email = body.email.strip().lower()
    try:
        result = db.auth.sign_up({"email": email, "password": body.password})
    except Exception as exc:
        logger.info("signup rejected (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=400,
            detail="تعذر إنشاء الحساب. تحقق من البيانات أو استخدم تسجيل الدخول.",
        )

    user = getattr(result, "user", None)
    user_id = getattr(user, "id", None)
    session = getattr(result, "session", None)
    if not user_id:
        raise HTTPException(
            status_code=400,
            detail="تعذر إنشاء الحساب. تحقق من البيانات أو استخدم تسجيل الدخول.",
        )

    if not _ensure_profile_best_effort(
        service_db, user_id, email, body.twin_name, body.lang
    ):
        raise HTTPException(status_code=503, detail="تعذر تجهيز ملف الحساب. حاول مرة أخرى.")

    row = _get_profile_state(service_db, user_id)
    if not row or row.get("status") != "active":
        raise HTTPException(status_code=403, detail="الحساب غير متاح للتفعيل")

    if not session:
        response.status_code = 202
        return {
            "status": "pending",
            "requires_email_confirmation": True,
            "user_id": user_id,
            "token": None,
        }

    logger.info("signup completed")
    return {
        "token": session.access_token,
        "refresh_token": session.refresh_token,
        "user_id": user_id,
        "onboarded": bool(row.get("onboarded", False)),
        "account_status": "active",
    }


@router.post("/login")
async def login(body: LoginBody):
    db = get_db()
    service_db = get_service_role_db()
    email = body.email.strip().lower()
    try:
        result = db.auth.sign_in_with_password({"email": email, "password": body.password})
    except Exception:
        raise HTTPException(status_code=400, detail="بيانات الدخول غير صحيحة.")

    if not result.session or not result.user:
        raise HTTPException(status_code=400, detail="بيانات الدخول غير صحيحة.")
    if not _ensure_profile_best_effort(
        service_db, result.user.id, email, None, None
    ):
        raise HTTPException(status_code=503, detail="تعذر تجهيز ملف الحساب. حاول مرة أخرى.")

    row = _get_profile_state(service_db, result.user.id)
    account_status = _login_profile_status(row)
    return {
        "token": result.session.access_token,
        "refresh_token": result.session.refresh_token,
        "user_id": result.user.id,
        "onboarded": bool(row.get("onboarded", False)),
        "account_status": account_status,
        "restore_required": account_status == "pending_deletion",
        "deletion_date": row.get("deleted_at") if account_status == "pending_deletion" else None,
    }


@router.post("/refresh")
async def refresh_session(body: RefreshBody):
    try:
        result = get_db().auth.refresh_session(body.refresh_token)
        if not result.session or not result.user:
            raise HTTPException(status_code=401, detail="SESSION_REFRESH_FAILED")
        service_db = get_service_role_db()
        row = _get_profile_state(service_db, result.user.id)
        account_status = _login_profile_status(row)
        return {
            "token": result.session.access_token,
            "refresh_token": result.session.refresh_token,
            "user_id": result.user.id,
            "account_status": account_status,
            "restore_required": account_status == "pending_deletion",
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.info("Session refresh rejected (%s)", type(exc).__name__)
        raise HTTPException(status_code=401, detail="SESSION_REFRESH_FAILED") from exc


@router.get("/pending-deletion")
async def pending_deletion_status(
    user_id: str = Depends(get_pending_deletion_user_id),
):
    row = _get_profile_state(get_service_role_db(), user_id)
    if not row:
        raise HTTPException(status_code=503, detail="تعذر التحقق من حالة الحساب")
    if row.get("status") != "pending_deletion" or row.get("deletion_started_at"):
        raise HTTPException(status_code=409, detail="استعادة الحساب لم تعد متاحة")
    return {
        "pending": True,
        "restore_possible": True,
        "user_id": user_id,
        "deletion_date": row.get("deleted_at"),
    }


@router.post("/forgot-password")
async def forgot_password(body: ForgotBody):
    try:
        get_db().auth.reset_password_for_email(
            body.email.strip(), {"redirect_to": "mytwin://reset"}
        )
    except Exception as exc:
        logger.warning("forgot-password request could not be completed (%s)", type(exc).__name__)
    return {"success": True, "message": "إن كان البريد مسجلًا فستصلك رسالة الاستعادة."}


@router.get("/verify-token")
async def verify_token(user_id: str = Depends(get_current_user_id)):
    return {"valid": True, "user_id": user_id}


@router.post("/google")
async def google():
    raise HTTPException(status_code=501, detail="تسجيل الدخول عبر Google غير متاح حاليًا.")
