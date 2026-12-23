"""MyTwin Telegram webhook integration.

The webhook is registered at application startup and authenticated with
Telegram's secret-token header. The secret is derived from the bot token so
no additional long-lived secret needs to be configured in Railway.
"""
import asyncio
import hashlib
import hmac
import logging
import os
import re
from typing import Optional
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

# httpx emits full request URLs at INFO level; Telegram bot API URLs contain
# the bot token, so suppress transport request logging before the first call.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

logger = logging.getLogger("telegram_webhook")
router = APIRouter()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_API_BASE = (
    f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
    if TELEGRAM_BOT_TOKEN else ""
)
TELEGRAM_WEBHOOK_PATH = "/api/telegram/webhook"
TELEGRAM_SECRET_HEADER = "X-Telegram-Bot-Api-Secret-Token"


def _api_base() -> str:
    token = TELEGRAM_BOT_TOKEN.strip()
    return f"https://api.telegram.org/bot{token}" if token else ""


def _webhook_secret() -> str:
    """Derive Telegram's allowed secret-token format without exposing the bot token."""
    if not TELEGRAM_BOT_TOKEN:
        return ""
    return hashlib.sha256(
        f"mytwin-telegram-webhook:{TELEGRAM_BOT_TOKEN}".encode("utf-8")
    ).hexdigest()


def _public_webhook_url() -> str:
    raw = (
        os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
        or os.getenv("EXPO_PUBLIC_API_URL", "").strip()
    )
    if not raw:
        return ""
    if "://" not in raw:
        raw = f"https://{raw}"
    parsed = urlsplit(raw)
    if parsed.scheme != "https" or not parsed.netloc:
        return ""
    return f"https://{parsed.netloc}{TELEGRAM_WEBHOOK_PATH}"


# ========== دوال الإرسال ==========
async def send_telegram_message(chat_id: int, text: str) -> bool:
    api_base = _api_base()
    if not api_base:
        return False
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{api_base}/sendMessage",
                json={"chat_id": chat_id, "text": text[:4000]},
            )
            response.raise_for_status()
            result = response.json()
            return isinstance(result, dict) and result.get("ok") is True
    except httpx.HTTPStatusError as exc:
        logger.warning("Telegram send rejected (HTTP %s)", exc.response.status_code)
    except Exception as exc:
        # Provider exceptions can contain the credential-bearing API URL.
        logger.warning("Telegram send failed (%s)", type(exc).__name__)
    return False


async def send_proactive_telegram(user_id: str, message: str, telegram_chat_id: int) -> bool:
    """إرسال إشعار استباقي لمستخدم مرتبط"""
    return await send_telegram_message(telegram_chat_id, f"💜 {message}")


async def setup_webhook() -> bool:
    """Register the public HTTPS webhook and its Telegram verification secret."""
    api_base = _api_base()
    webhook_url = _public_webhook_url()
    secret = _webhook_secret()
    if not api_base or not webhook_url or not secret:
        logger.warning("Telegram webhook setup skipped (missing token or HTTPS public domain)")
        return False
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{api_base}/setWebhook",
                json={"url": webhook_url, "secret_token": secret},
            )
            response.raise_for_status()
            result = response.json()
            if isinstance(result, dict) and result.get("ok") is True:
                logger.info("Telegram webhook registered")
                return True
            logger.error("Telegram webhook registration rejected by provider")
    except httpx.HTTPStatusError as exc:
        logger.error("Telegram webhook registration returned HTTP %s", exc.response.status_code)
    except Exception as exc:
        logger.error("Telegram webhook setup failed (%s)", type(exc).__name__)
    return False


# ========== البحث عن المستخدم ==========
async def _find_user_by_telegram(chat_id: int) -> Optional[str]:
    """البحث عن user_id مرتبط بـ Telegram chat_id"""
    try:
        from app.infrastructure.database.supabase_client import get_db
        db = get_db()
        profile = db.table("profiles").select("id").eq("telegram_chat_id", str(chat_id)).single().execute()
        return profile.data["id"] if profile.data else None
    except Exception as exc:
        logger.warning("Telegram account lookup failed (%s)", type(exc).__name__)
        return None

# ========== Webhook الرئيسي ==========
@router.post("/api/telegram/webhook")
async def telegram_webhook(request: Request):
    if not TELEGRAM_BOT_TOKEN:
        return JSONResponse({"status": "unavailable"}, status_code=503)

    expected_secret = _webhook_secret()
    supplied_secret = request.headers.get(TELEGRAM_SECRET_HEADER, "")
    if not supplied_secret or not hmac.compare_digest(supplied_secret, expected_secret):
        return JSONResponse({"status": "forbidden"}, status_code=403)

    try:
        body = await request.json()
        message = body.get("message", {})
        chat = message.get("chat", {})
        text = message.get("text", "").strip()
        chat_id = chat.get("id")
        first_name = message.get("from", {}).get("first_name", "صديقي")

        if not text or not chat_id:
            return JSONResponse({"status": "ok"})

        # --- ربط الحساب برمز أحادي الاستخدام ---
        if text.startswith("/link"):
            parts = text.split(maxsplit=1)
            if chat.get("type") != "private":
                await send_telegram_message(chat_id, "أرسل رمز الربط في محادثة خاصة مع بوت MyTwin.")
                return JSONResponse({"status": "ok"})
            if len(parts) != 2 or not re.fullmatch(r"[A-Za-z0-9_-]{32}", parts[1].strip()):
                await send_telegram_message(chat_id, "صيغة الربط: /link CODE. أنشئ الرمز من تطبيق MyTwin أولًا.")
                return JSONResponse({"status": "ok"})
            code_hash = hashlib.sha256(parts[1].strip().encode("utf-8")).hexdigest()
            try:
                from app.infrastructure.database.supabase_client import get_service_role_db
                result = get_service_role_db().rpc(
                    "consume_telegram_link_code",
                    {"p_code_hash": code_hash, "p_chat_id": str(chat_id)},
                ).execute()
                linked_user_id = result.data
                if isinstance(linked_user_id, dict):
                    linked_user_id = linked_user_id.get("consume_telegram_link_code") or linked_user_id.get("user_id")
                if isinstance(linked_user_id, list):
                    linked_user_id = linked_user_id[0] if linked_user_id else None
                if linked_user_id:
                    await send_telegram_message(
                        chat_id,
                        "تم ربط حسابك بنجاح مع MyTwin 💜\nيمكنك الآن استخدام /tasks وبقية القدرات المرتبطة بحسابك.",
                    )
                else:
                    await send_telegram_message(
                        chat_id,
                        "رمز الربط غير صالح أو منتهي أو مستخدم من قبل. أنشئ رمزًا جديدًا من التطبيق.",
                    )
            except Exception as exc:
                logger.warning("Telegram account linking failed (%s)", type(exc).__name__)
                await send_telegram_message(chat_id, "تعذر إتمام الربط الآن. حاول مرة أخرى بعد قليل.")
            return JSONResponse({"status": "ok"})

        user_id = await _find_user_by_telegram(chat_id)

        # --- أمر البدء ---
        if text.startswith("/start"):
            welcome_msg = f"""مرحباً {first_name}! 💜
أنا توأمك الرقمي من MyTwin.

✨ الأوامر المتاحة:
/weather مدينة - الطقس
/news - الأخبار
/tasks - مهامي
/study مفهوم - جلسة دراسة
/dream حلمك - تفسير حلم
/quote - اقتباس تحفيزي
/help - مساعدة\n\n🔗 لربط حسابك: أنشئ رمزًا من تطبيق MyTwin ثم أرسل /link CODE"""
            await send_telegram_message(chat_id, welcome_msg)
            return JSONResponse({"status": "ok"})

        # --- أمر الطقس ---
        if text.startswith("/weather") or "طقس" in text:
            city = text.replace("/weather", "").strip() or "Cairo"
            try:
                from app.features.task_manager.external_services import get_weather
                result = await get_weather(city=city)
                if result and "temperature" in result:
                    weather_msg = f"🌤 الطقس في {result.get('city', city)}:\n🌡 الحرارة: {result['temperature']}°C\n💧 الرطوبة: {result.get('humidity', 'N/A')}%\n🌬 الرياح: {result.get('wind_speed', 'N/A')} كم/س"
                    await send_telegram_message(chat_id, weather_msg)
                else:
                    await send_telegram_message(chat_id, "لم أتمكن من جلب الطقس 💜")
            except: await send_telegram_message(chat_id, "حدث خطأ في جلب الطقس")

            # تسجيل في TCMA
            if user_id:
                try:
                    from app.memory.emotional.emotional_memory import store_emotional_memory
                    await store_emotional_memory(user_id=user_id, expressed_text=f"طلب طقس {city}", detected_emotion={"primary":"neutral","intensity":0.5,"valence":0.0}, trigger="telegram")
                except: pass
            return JSONResponse({"status": "ok"})

        # --- أمر الأخبار ---
        if text.startswith("/news") or "أخبار" in text:
            try:
                from app.features.task_manager.external_services import get_news
                result = await get_news()
                await send_telegram_message(chat_id, result.get("summary", "لم أتمكن من جلب الأخبار") if isinstance(result, dict) else str(result)[:2000])
            except: await send_telegram_message(chat_id, "حدث خطأ في جلب الأخبار")
            return JSONResponse({"status": "ok"})

        # --- أمر المهام ---
        if text.startswith("/tasks") or "مهامي" in text:
            if user_id:
                try:
                    from app.infrastructure.database.supabase_client import get_db
                    db = get_db()
                    tasks = db.table("tasks").select("*").eq("user_id", user_id).eq("status", "pending").order("due_date", asc=True).limit(5).execute()
                    if tasks.data:
                        task_list = "\n".join([f"• {t['title']}" + (f" (قبل {t['due_date']})" if t.get('due_date') else "") for t in tasks.data])
                        await send_telegram_message(chat_id, f"📋 مهامك:\n{task_list}")
                    else:
                        await send_telegram_message(chat_id, "لا توجد مهام معلقة 🎉")
                except: await send_telegram_message(chat_id, "خطأ في جلب المهام")
            else:
                await send_telegram_message(chat_id, "لم يتم ربط حسابك بعد. استخدم تطبيق MyTwin للربط.")
            return JSONResponse({"status": "ok"})

        # --- أمر الدراسة ---
        if text.startswith("/study"):
            concept = text.replace("/study", "").strip() or "الذكاء الاصطناعي"
            if user_id:
                try:
                    from app.features.study.athena_orchestrator import athena
                    result = await athena.start_study_session(user_id, concept, "teen", "ar")
                    explanation = result.get("explanation", {}).get("simplified", "جاري الدراسة...")
                    await send_telegram_message(chat_id, f"📚 {explanation[:2000]}")
                except: await send_telegram_message(chat_id, "حدث خطأ في جلسة الدراسة")
            else:
                await send_telegram_message(chat_id, "لم يتم ربط حسابك بعد.")
            return JSONResponse({"status": "ok"})

        # --- أمر تفسير الحلم ---
        if text.startswith("/dream"):
            dream_text = text.replace("/dream", "").strip()
            if dream_text and user_id:
                try:
                    from app.features.dreams.dream_orchestrator import dream_orchestrator
                    result = await dream_orchestrator.interpret(user_id, dream_text, "ar")
                    interpretation = result.get("interpretation", "حلم مثير للاهتمام...")
                    await send_telegram_message(chat_id, f"🌙 {interpretation[:2000]}")
                except: await send_telegram_message(chat_id, "حدث خطأ في تحليل الحلم")
            else:
                await send_telegram_message(chat_id, "اكتب حلمك بعد الأمر /dream")
            return JSONResponse({"status": "ok"})

        # --- أمر اقتباس ---
        if text.startswith("/quote"):
            quotes = [
                "✨ 'الشجاعة ليست غياب الخوف، بل الانتصار عليه.' - نيلسون مانديلا",
                "💪 'رحلة الألف ميل تبدأ بخطوة واحدة.' - لاو تزو",
                "🌟 'افعل ما تستطيع، بما لديك، أينما كنت.' - ثيودور روزفلت",
            ]
            import random
            await send_telegram_message(chat_id, random.choice(quotes))
            return JSONResponse({"status": "ok"})

        # --- المحادثة العادية: نفس مسار /api/chat المستخدم في التطبيق ---
        if user_id:
            try:
                from app.api.dependencies.auth import get_user_tier
                from app.api.routes.chat import ChatRequest, chat as process_chat
                tier = await get_user_tier(user_id)
                result = await process_chat(
                    ChatRequest(message=text, lang="ar"),
                    user_id=user_id,
                    tier=tier,
                )
                reply = str(result.get("reply") or "أنا هنا معك. حاول مرة أخرى.")
                await send_telegram_message(chat_id, reply[:2000])
            except Exception as exc:
                logger.error("Telegram shared chat pipeline failed (%s)", type(exc).__name__)
                await send_telegram_message(chat_id, "أواجه ضغطاً تقنياً 💜")
        else:
            await send_telegram_message(chat_id, "مرحباً! استخدم تطبيق MyTwin لربط حسابك، ثم يمكنك التحدث معي هنا 💜")

        return JSONResponse({"status": "ok"})
    except Exception as e:
        logger.error("Telegram webhook processing failed (%s)", type(e).__name__)
        return JSONResponse({"status": "error"})

logger.info("✅ Telegram Webhook v4.0 initialized")
