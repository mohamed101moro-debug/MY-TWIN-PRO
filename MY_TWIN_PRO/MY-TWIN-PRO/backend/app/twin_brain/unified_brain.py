"""Unified Twin Brain v11 — extra_context من Soul Kernel + DNA في الاستجابة."""
import logging
import inspect
import re
import json
from typing import Dict, Any, Optional, Callable
from datetime import datetime, timezone
logger = logging.getLogger("unified_brain")
from app.twin_state.unified_emotion import unified_emotion_engine
from app.memory.unified_memory import unified_memory_engine
from app.twin_brain.identity_service import get_identity_context
from app.twin_brain.response_builder import build_response, build_response_stream
from app.twin_state.emotional_momentum import emotional_momentum_engine
from app.twin_state.cognitive_load import cognitive_load_engine
from app.twin_state.salience_engine import salience_engine
from app.twin_state.internal_state import twin_internal_state
from app.domain.services.limits_service import get_usage_summary
SILENCE_MS = {"comfort": 2200, "reassure": 1600, "listen": 2500, "celebrate": 800, "reflect": 1800}
async def get_personality_dna(user_id): return await twin_internal_state.get_personality_dna(user_id)
async def save_personality_dna(user_id, dna): return await twin_internal_state.update_personality_dna(user_id, dna)
class UnifiedTwinBrain:
    FULL_RESPONSE_TIERS = {"premium", "pro", "yearly"}
    def _importance(self, intensity, bond):
        imp = 50 + int(intensity * 20)
        if intensity >= 0.8 or bond >= 80: imp = max(imp, 85)
        return min(100, imp)
    async def process(self, user_id, message, lang="ar", perception=None, history=None,
                      device_info=None, tier="free", mode=None, extra_context: str = "",
                      on_token: Optional[Callable[[str], Any]] = None) -> Dict[str, Any]:
        start = datetime.now(timezone.utc)
        perception = perception or {}
        can_send, remaining = True, 0
        try:
            usage = get_usage_summary(user_id, tier)
            remaining = int((usage.get("messages") or {}).get("remaining", 0))
        except Exception:
            remaining = 0
        identity = await get_identity_context(user_id, lang)
        emo = await unified_emotion_engine.analyze(user_id=user_id, text=message, lang=lang)
        current_emotion, real_emotion = emo["primary_emotion"], emo["real_emotion"]
        intensity = emo["intensity"]
        mem = await unified_memory_engine.retrieve(user_id=user_id, query=message, current_emotion=current_emotion, limit=5)
        relevant = mem.get("memories", [])
        dna = await get_personality_dna(user_id)
        from app.twin_state.relationship_service import load as load_relationship
        rel = await load_relationship(user_id)
        bond, phase = rel.get("bond_level", 0), rel.get("stage", "stranger")
        try:
            mom = await emotional_momentum_engine.update_momentum(user_id=user_id, detected_emotion=real_emotion, emotion_intensity=intensity)
            effective = mom.get("current_emotion", real_emotion)
        except Exception: effective = real_emotion
        intent = self._determine_intent(effective)
        behavior = self._decide_behavior(intent)
        device_info = device_info if isinstance(device_info, dict) else {}
        life_observation, steps_today = await self._life_observation(user_id, message, device_info)
        battery = device_info.get("battery_level")
        try:
            battery_level = max(0, min(100, int(battery))) if isinstance(battery, (int, float)) else None
        except (ValueError, OverflowError):
            battery_level = None
        device_observation = {
            "semantic_interpretation": str(device_info.get("semantic_interpretation") or "")[:240],
            "contextual_prompt": str(device_info.get("contextual_prompt") or "")[:360],
            "activity": str(device_info.get("activity") or "")[:80],
            "is_night": device_info.get("is_night") is True,
            "user_walking": device_info.get("user_walking") is True,
            "battery_level": battery_level,
        }
        if steps_today:
            try:
                await unified_memory_engine.store_engine_output(user_id, "life_log", {
                    "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                    "steps": steps_today,
                    "source": "pedometer",
                })
            except Exception as exc:
                logger.warning("Life-log persistence failed (%s)", type(exc).__name__)

        strategy = {"goal": intent["goal"], "tone": behavior["tone"], "personality_dna": dna,
                    "emotion": effective,
                    "task": "emotional" if effective in {"sadness", "fear", "anger", "love"} else "general",
                    "engine_context": f"[STATE] Emotion: {effective} | Bond: {bond} | Tier: {tier} "
                                      + (extra_context or "")
                                      + "\n[DEVICE_OBSERVATION] " + json.dumps(device_observation, ensure_ascii=False)
                                      + f"\n[LIFE_OBSERVATION] {life_observation}"}
        emotion_context = {"current_emotion": current_emotion, "real_emotion": effective, "intensity": intensity,
                           "bond_level": bond, "relationship_phase": phase}
        memory_context = {"recent_conversations": [
            {"role": "user", "content": m.get("content", ""), "importance": m.get("importance", 50)}
            for m in relevant
        ], "insights": mem.get("insights", [])}
        if on_token is None:
            reply = await build_response(
                user_id=user_id, message=message, identity_context=identity,
                emotion_context=emotion_context, memory_context=memory_context,
                strategy=strategy, lang=lang, tier=tier,
            )
        else:
            chunks = []
            async for chunk in build_response_stream(
                user_id=user_id, message=message, identity_context=identity,
                emotion_context=emotion_context, memory_context=memory_context,
                strategy=strategy, lang=lang, tier=tier,
            ):
                chunks.append(chunk)
                callback_result = on_token(chunk)
                if inspect.isawaitable(callback_result):
                    await callback_result
            reply = "".join(chunks)
            if not reply.strip():
                raise RuntimeError("empty_stream_response")
        # Safety validation is part of the canonical brain, before any assistant
        # output is committed to memory.
        from app.safety.safety_layer import validate_response
        from app.core.living_messages import CRISIS_NOTE
        safety = validate_response(reply, message)
        if safety.action == "regenerate":
            reply = "دعني أصغِ بشكل أدق. أنا معك، وأفهم ما تشاركه."
        elif safety.action == "crisis" and safety.notes and CRISIS_NOTE not in reply:
            reply = reply + "\n\n" + CRISIS_NOTE

        importance = self._importance(intensity, bond)
        await unified_memory_engine.store(user_id=user_id, content=message, reply=reply, emotion=effective, importance=importance, lang=lang)
        try:
            from app.twin_state.relationship_service import update as update_relationship
            await update_relationship(
                user_id,
                emotion={"primary": effective, "intensity": intensity},
                message=message,
            )
        except Exception as exc:
            logger.warning("Relationship progression persistence failed (%s)", type(exc).__name__)
        try: await cognitive_load_engine.evaluate_load(user_id=user_id, current_task="conversation", task_complexity=intensity)
        except Exception: pass
        try: await salience_engine.evaluate_salience(user_id=user_id, event={"type": "message", "content": message[:200], "emotion": effective})
        except Exception: pass
        evolved = self._evolve_dna(dna, self._assess_quality(effective))
        try:
            await save_personality_dna(user_id, evolved)
        except Exception as exc:
            logger.warning("Personality DNA persistence deferred (%s)", type(exc).__name__)

        # Canonical post-interaction persistence runs exactly once in the brain,
        # regardless of whether the HTTP response is streamed or buffered.
        try:
            from app.twin_state.experience_engine import experience_engine
            await experience_engine.process_event(user_id, {
                "type": "message", "content": message[:200], "emotion": effective,
                "importance": importance,
            })
        except Exception as exc:
            logger.warning("Experience persistence failed (%s)", type(exc).__name__)
        try:
            from app.twin_state.working_memory import working_memory
            await working_memory.add_interaction(user_id, message, reply, effective)
        except Exception as exc:
            logger.warning("Working-memory persistence failed (%s)", type(exc).__name__)
        try:
            from app.memory.archive.raw_archive import archive_message
            await archive_message(user_id, message, "user", {"primary": effective, "intensity": intensity})
            await archive_message(user_id, reply, "twin", {"primary": effective, "intensity": intensity})
        except Exception as exc:
            logger.warning("Raw archive persistence failed (%s)", type(exc).__name__)
        try:
            from app.twin_state.world_model import world_model_engine
            await world_model_engine.update_world(user_id, message, reply)
        except Exception as exc:
            logger.warning("World-model update failed (%s)", type(exc).__name__)

        expression = {"breath": "normal", "smile": 0.0, "pause": 0.0, "concern": 0.0}
        if effective in {"sadness", "fear"}:
            expression.update(breath="deep", pause=1.2, concern=0.7)
        elif effective == "joy":
            expression.update(smile=0.7, breath="bright")
        latency = (datetime.now(timezone.utc) - start).total_seconds() * 1000
        return {"reply": reply, "tone": behavior["tone"], "emotion": effective, "intensity": intensity,
                "silence_ms": SILENCE_MS.get(intent["intent"], 1500), "energy": 0.5, "bond_level": bond,
                "phase": phase, "latency_ms": round(latency, 2),
                "limits": {"can_send": can_send, "remaining": remaining},
                "memory_surfaced": relevant[0] if relevant else None,
                "memory_importance": importance, "personality_dna": evolved,
                "expression_intent": expression, "life_observation": life_observation}

    async def _life_observation(self, user_id: str, message: str, device_info: Dict[str, Any]):
        body_words = ["رجل", "قدم", "ظهر", "كتف", "رأس", "صداع", "تعب", "إرهاق", "نوم", "مشي", "خطوات", "رياضة"]
        contextual = str(device_info.get("contextual_prompt") or "")[:500]
        match = re.search(r"(\d[\d,]*)\s*خطوة", contextual)
        steps_today = min(1_000_000, int(match.group(1).replace(",", ""))) if match else 0
        yesterday = 0
        try:
            logs = await unified_memory_engine.get_engine_outputs(user_id, "life_log", limit=3)
            for row in logs:
                import json
                raw = str(row.get("content") or "{}")
                payload = json.loads(raw.split("]", 1)[1].strip() if raw.startswith("[ENGINE:") and "]" in raw else raw)
                yesterday = max(yesterday, int(payload.get("steps", 0) or 0))
        except Exception:
            pass
        if not any(word in (message or "") for word in body_words):
            return f"steps_today={steps_today or 'unknown'} steps_yesterday={yesterday or 'unknown'}", steps_today
        if steps_today > 8000:
            observation = (
                f"لاحظت أنك مشيت {steps_today} خطوة اليوم"
                + (f" و{yesterday} بالأمس" if yesterday else "")
                + " — قد يفسر ذلك الإرهاق. لا أستنتج سببًا طبيًا من الخطوات وحدها."
            )
        elif steps_today:
            observation = f"خطواتك اليوم {steps_today} ضمن نشاطك المسجل؛ لا أربطها بتعب غير عادي."
        else:
            observation = "ليس لدي سجل نشاط كافٍ اليوم لأربطه بما تشعر به."
        return observation, steps_today

    def _determine_intent(self, emotion):
        return {"sadness": {"intent": "comfort", "goal": "مواساة"}, "fear": {"intent": "reassure", "goal": "طمأنة"},
                "anger": {"intent": "listen", "goal": "استماع"}, "joy": {"intent": "celebrate", "goal": "مشاركة الفرح"}}.get(
            emotion, {"intent": "reflect", "goal": "حضور"})
    def _decide_behavior(self, intent):
        tones = {"comfort": "soft_warm", "reassure": "calm_steady", "listen": "gentle_patient",
                 "celebrate": "warm_enthusiastic", "reflect": "calm_observant"}
        return {"behavior": intent["intent"], "tone": tones.get(intent["intent"], "neutral_warm")}
    def _assess_quality(self, emotion): return "positive" if emotion in ["joy", "love"] else "neutral"
    def _evolve_dna(self, dna, quality):
        d = 0.01
        return {"empathy": min(1.0, dna.get("empathy", 0.85) + d), "curiosity": min(1.0, dna.get("curiosity", 0.80) + d)}
unified_brain = UnifiedTwinBrain()
logger.info("✅ Unified Brain v11 (kernel-ready)")
