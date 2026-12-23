"""Proactive notification delivery through the Expo token registered by the mobile app."""
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class ProactiveNotifications:
    async def send_proactive_message(self, user_id: str, message: str, data: Dict = None, lang: str = "ar") -> bool:
        try:
            from datetime import datetime, timezone
            from app.infrastructure.database.supabase_client import get_db
            db = get_db()
            result = db.table("profiles").select("push_token,push_settings").eq("id", user_id).limit(1).execute()
            profile = result.data[0] if result.data else None
            if not profile:
                return False
            settings = profile.get("push_settings") or {}
            if not isinstance(settings, dict) or settings.get("enabled") is not True or settings.get("proactive_enabled") is not True:
                logger.info("Proactive notification skipped: user has not opted in")
                return False
            token = profile.get("push_token")
            if not token:
                logger.info("Proactive notification skipped: no registered Expo token")
                return False

            from app.infrastructure.push.expo_push import send_push
            title = "توأمك" if lang == "ar" else "Your Twin"
            payload = data or {"type": "proactive", "feature": "life_coach"}
            sent = await send_push(token, title, message, payload)
            if not sent:
                return False

            try:
                db.table("proactive_notifications").insert({
                    "user_id": user_id,
                    "title": title,
                    "body": message,
                    "type": str(payload.get("feature") or payload.get("type") or "proactive"),
                    "sent_at": datetime.now(timezone.utc).isoformat(),
                }).execute()
            except Exception as exc:
                logger.warning("Proactive notification history write failed (%s)", type(exc).__name__)
            return True
        except Exception as exc:
            logger.error("Proactive notification failed (%s)", type(exc).__name__)
            return False

    async def process_user(self, user_id: str, context: Dict, history: list) -> Optional[Dict]:
        try:
            from app.features.life_coach.digital_twin_core import digital_twin_core
            proactive = digital_twin_core.generate_proactive_message(context, history)
            if proactive and proactive.get("priority", 0) > 0.7:
                lang = context.get("lang", "ar")
                sent = await self.send_proactive_message(user_id, proactive["message"], lang=lang)
                if sent:
                    return {"user_id": user_id, "message": proactive["message"], "sent": True}
        except Exception as exc:
            logger.error("Error processing proactive for user (%s)", type(exc).__name__)
        return None


proactive_notifications = ProactiveNotifications()
