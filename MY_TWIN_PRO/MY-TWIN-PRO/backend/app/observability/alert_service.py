"""
Alert Service v2.0 – نظام تنبيهات متكامل
=============================================
يدعم: Slack، Telegram، Discord، Email.
يتكامل مع system_monitor لتحليل المقاييس.
"""
import asyncio
import logging
import os
from typing import Dict, Any, Optional
from datetime import datetime, timezone

import httpx

logger = logging.getLogger("alert_service")


async def _deliver(channel: str, url: str, payload: Dict[str, Any]) -> bool:
    """Send one alert and report success only for a 2xx response.

    Never log URLs, request bodies, bot tokens, or exception text because
    provider exceptions can include credential-bearing request URLs.
    """
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
        return 200 <= response.status_code < 300
    except httpx.HTTPStatusError as exc:
        logger.error("%s alert delivery returned HTTP %s", channel, exc.response.status_code)
    except Exception as exc:
        logger.error("%s alert delivery failed (%s)", channel, type(exc).__name__)
    return False


async def send_alert(
    message: str,
    severity: str = "warning",
    source: str = "system",
    metrics: Optional[Dict[str, Any]] = None
) -> bool:
    """Deliver an alert to configured channels; no channel is required.

    Configuration is read at call time so Railway variable changes do not
    require a process restart to be observed by this module.
    """
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    emoji = {
        "info": "ℹ️",
        "warning": "⚠️",
        "critical": "🔴",
        "emergency": "🚨",
    }.get(severity, "⚠️")
    formatted_message = (
        f"{emoji} [{severity.upper()}] {source}\n"
        f"⏰ {timestamp}\n📋 {message}"
    )
    if metrics:
        formatted_message += f"\n📊 Metrics: {metrics}"

    deliveries = []
    slack_webhook = os.getenv("SLACK_WEBHOOK_URL", "").strip()
    telegram_chat = os.getenv("TELEGRAM_ALERT_CHAT_ID", "").strip()
    telegram_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    discord_webhook = os.getenv("DISCORD_WEBHOOK_URL", "").strip()

    if slack_webhook:
        deliveries.append(_deliver("Slack", slack_webhook, {"text": formatted_message}))
    if telegram_chat and telegram_token:
        telegram_url = f"https://api.telegram.org/bot{telegram_token}/sendMessage"
        deliveries.append(_deliver(
            "Telegram",
            telegram_url,
            {"chat_id": telegram_chat, "text": formatted_message},
        ))
    if discord_webhook:
        deliveries.append(_deliver(
            "Discord",
            discord_webhook,
            {"content": formatted_message[:2000]},
        ))

    if not deliveries:
        logger.warning("Alert not delivered: no alert destination is configured")
        return False

    results = await asyncio.gather(*deliveries)
    return any(results)


# ============================================================
# فحوصات صحية
# ============================================================
async def check_system_health() -> Dict[str, Any]:
    """
    فحص صحة النظام وإرسال تنبيهات إذا لزم الأمر.
    """
    issues = []

    # 1. فحص Supabase
    try:
        from app.infrastructure.database.supabase_client import get_db
        db = get_db()
        db.table("profiles").select("id", count="exact").limit(1).execute()
    except Exception as e:
        issues.append(f"Supabase: {str(e)[:100]}")

    # 2. فحص Redis
    try:
        from app.core.redis_config import get_redis, REDIS_AVAILABLE
        if REDIS_AVAILABLE:
            redis = get_redis()
            redis.ping()
    except Exception as e:
        issues.append(f"Redis: {str(e)[:100]}")

    # 3. فحص AI APIs
    try:
        from app.infrastructure.ai.provider_router import provider_router
        test = await provider_router.generate("ping", language="en")
        if not test:
            issues.append("AI APIs: No response")
    except Exception as e:
        issues.append(f"AI APIs: {str(e)[:100]}")

    if issues:
        await send_alert(
            f"مشاكل في صحة النظام:\n" + "\n".join(f"• {i}" for i in issues),
            severity="critical",
            source="health_check"
        )

    return {
        "healthy": len(issues) == 0,
        "issues": issues,
        "checked_at": datetime.now(timezone.utc).isoformat()
    }

async def check_health_metrics(metrics: Dict[str, Any]) -> None:
    """فحص المقاييس وإرسال تنبيهات حسب الحدود"""
    if metrics.get("p95_latency_ms", 0) > 3000:
        await send_alert(f"زمن استجابة مرتفع: P95 = {metrics['p95_latency_ms']}ms", severity="critical", metrics=metrics)
    if metrics.get("error_count", 0) > 50:
        await send_alert(f"معدل أخطاء مرتفع: {metrics['error_count']} خطأ", severity="critical", metrics=metrics)
    if metrics.get("memory_usage_percent", 0) > 90:
        await send_alert(f"استهلاك ذاكرة مرتفع: {metrics['memory_usage_percent']}%", severity="warning", metrics=metrics)

logger.info("✅ Alert Service v2.0 initialized")
