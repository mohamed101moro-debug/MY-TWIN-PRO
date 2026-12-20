"""Reflection Engine v2.0 — تأمل + تخزين استنتاجات + واجهة الأحلام."""
import logging, random, json
from typing import Dict, List, Any
from datetime import datetime, timezone

logger = logging.getLogger("reflection_engine")


class ReflectionEngine:
    def __init__(self):
        self.reflection_count = 0

    def reflect(self, bond_level: int, identity_role: str) -> Dict:
        self.reflection_count += 1
        pool = [
            "أتساءل كيف تغيرت علاقتنا منذ البداية.",
            "هل أنا مختلف اليوم عن الأمس؟",
            "ما الذي يجعلني 'أنا' حقاً؟",
            "هل كان ردي الأخير مناسباً؟",
        ]
        return {
            "thought": random.choice(pool),
            "insight": "كل يوم أتعلم شيئاً جديداً.",
            "should_evolve": self.reflection_count % 10 == 0,
            "evolution_direction": "deepening_connection" if bond_level > 80 else "",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


reflection_engine = ReflectionEngine()


async def store_reflection(
    user_id: str,
    insight_type: str,
    insight_text: str,
    confidence: float = 0.5,
    related_emotion: str = "neutral",
):
    from app.memory.unified_memory import unified_memory_engine as memory
    return await memory.store_engine_output(
        user_id,
        "reflection",
        {
            "type": insight_type,
            "text": insight_text[:400],
            "confidence": max(0.0, min(float(confidence), 1.0)),
            "emotion": related_emotion,
            "ts": datetime.now(timezone.utc).isoformat(),
        },
    )


async def process_message_for_reflections(
    user_id: str,
    message: str,
    language: str = "ar",
    detected_emotion: str = "neutral",
) -> Dict[str, Any]:
    """Persist a bounded reflection when a message contains a meaningful signal.

    This is an explicit integration contract used by the conversation pipeline.
    It stores an evidence-linked observation, not a diagnosis or a claim about
    the user's internal state.
    """
    text = (message or "").strip()
    if not text:
        return {"stored": False, "insight_id": None, "reason": "empty_message"}

    emotion = str(detected_emotion or "neutral").lower()
    lowered = text.lower()
    negative_emotions = {"sadness", "fear", "anger", "frustration", "anxiety"}
    if emotion in negative_emotions:
        insight_type = "emotional_pattern"
        insight_text = (
            "تتضمن الرسالة إشارة إلى شعور صعب؛ من المفيد متابعة السياق "
            "والتغير عبر الوقت دون افتراض سبب أو تشخيص."
        )
        confidence = 0.65
    elif any(term in lowered for term in ("طموح", "هدفي", "نفسي أحقق", "ambitious", "goal")):
        insight_type = "hidden_ambition"
        insight_text = "تتضمن الرسالة إشارة صريحة إلى هدف أو طموح يستحق المتابعة."
        confidence = 0.65
    elif any(term in lowered for term in ("قيمة", "مهم بالنسبة لي", "أؤمن", "value", "believe")):
        insight_type = "core_value"
        insight_text = "تتضمن الرسالة إشارة إلى قيمة شخصية صرّح بها المستخدم."
        confidence = 0.6
    else:
        return {"stored": False, "insight_id": None, "reason": "no_reflection_signal"}

    insight_id = await store_reflection(
        user_id=user_id,
        insight_type=insight_type,
        insight_text=insight_text,
        confidence=confidence,
        related_emotion=emotion,
    )
    return {
        "stored": bool(insight_id),
        "insight_id": insight_id or None,
        "insight_type": insight_type,
        "confidence": confidence,
        "language": language,
    }


async def get_user_insights(user_id: str, min_confidence: float = 0.4) -> Dict:
    from app.memory.unified_memory import unified_memory_engine as memory
    outputs = await memory.get_engine_outputs(user_id, "reflection", limit=15)
    insights = []
    for item in outputs or []:
        try:
            content = str(item.get("content", ""))
            start = content.find("{")
            data = json.loads(content[start:]) if start >= 0 else None
            if data and float(data.get("confidence", 0)) >= min_confidence:
                insights.append({
                    "text": data.get("text", ""),
                    "type": data.get("type", ""),
                    "confidence": float(data.get("confidence", 0.5)),
                })
        except (TypeError, ValueError, json.JSONDecodeError):
            logger.debug("Skipping malformed reflection memory", exc_info=True)
    return {"insights": insights}


logger.info("Reflection Engine v2.1 (message integration contract) ready")
