"""Consent-gated preventive check-ins based on fresh per-user twin state."""
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from app.features.life_coach.preventive_coach import preventive_coach

logger = logging.getLogger(__name__)

_NEGATIVE_MOODS = {
    "sad", "sadness", "anxious", "anxiety", "stressed", "stress",
    "angry", "anger", "fearful", "afraid", "lonely", "depressed", "negative",
    "حزين", "قلق", "متوتر", "غاضب", "خائف", "وحيد", "مكتئب", "سلبي",
}


class PreventiveScheduler:
    def __init__(self):
        self.is_running = False

    async def start(self):
        if self.is_running:
            return
        self.is_running = True
        logger.info("Preventive Scheduler started")
        while self.is_running:
            try:
                await self._check_all_active_users()
            except Exception as exc:
                logger.error("Preventive scheduler cycle failed (%s)", type(exc).__name__)
            await asyncio.sleep(3600)

    async def _check_all_active_users(self):
        from app.infrastructure.database.supabase_client import get_db
        from app.features.life_coach.proactive_notifications import proactive_notifications

        db = get_db()
        now = datetime.now(timezone.utc)
        active_since = (now - timedelta(days=7)).isoformat()
        cooldown_since = (now - timedelta(hours=24)).isoformat()
        try:
            profiles = (
                db.table("profiles")
                .select("id,lang,last_active,push_token,push_settings")
                .eq("onboarded", True)
                .is_("deleted_at", "null")
                .gte("last_active", active_since)
                .order("last_active", desc=True)
                .limit(50)
                .execute()
            )
        except Exception as exc:
            logger.warning("Preventive scheduler profile query failed (%s)", type(exc).__name__)
            return

        for profile in profiles.data or []:
            user_id = profile.get("id")
            settings = profile.get("push_settings") or {}
            if not user_id or not profile.get("push_token"):
                continue
            if not isinstance(settings, dict) or settings.get("enabled") is not True or settings.get("proactive_enabled") is not True:
                continue
            try:
                recent = (
                    db.table("proactive_notifications").select("id")
                    .eq("user_id", user_id).eq("type", "preventive_coach")
                    .gte("sent_at", cooldown_since).limit(1).execute()
                )
                if recent.data:
                    continue

                state_result = (
                    db.table("twin_internal_states")
                    .select("mood,energy_level,updated_at")
                    .eq("user_id", user_id).order("updated_at", desc=True).limit(1).execute()
                )
                if not state_result.data:
                    continue
                state_row = state_result.data[0]
                updated_at = state_row.get("updated_at")
                if not updated_at:
                    continue
                state_time = datetime.fromisoformat(str(updated_at).replace("Z", "+00:00"))
                if now - state_time > timedelta(hours=48) or state_time > now + timedelta(minutes=5):
                    continue
                try:
                    energy_ratio = float(state_row.get("energy_level"))
                except (TypeError, ValueError):
                    continue
                if not 0.0 <= energy_ratio <= 1.0:
                    continue

                current_state = {"energy": round(energy_ratio * 100)}
                mood = str(state_row.get("mood") or "").strip().lower()
                if mood in _NEGATIVE_MOODS:
                    current_state["mood_valence"] = 0.2
                lang = profile.get("lang") if profile.get("lang") in ("ar", "en") else "ar"

                # check_and_intervene is synchronous; only Expo delivery is awaited.
                result = preventive_coach.check_and_intervene(user_id, current_state, [], lang)
                message = result.get("intervention_message") or ""
                if not result.get("should_intervene") or not message:
                    continue
                sent = await proactive_notifications.send_proactive_message(
                    user_id,
                    message,
                    {"type": "proactive", "feature": "preventive_coach", "intervention_level": result.get("intervention_level")},
                    lang=lang,
                )
                if sent:
                    logger.info("Preventive check-in delivered for user %s", user_id)
            except Exception as exc:
                logger.warning("Preventive check-in skipped for one user (%s)", type(exc).__name__)

    def stop(self):
        self.is_running = False


preventive_scheduler = PreventiveScheduler()
