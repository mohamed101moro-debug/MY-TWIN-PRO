"""Reflection Engine v2.1 — evidence-based signal extraction and TCMA storage."""
import json
import logging
import random
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger("reflection_engine")


class ReflectionEngine:
    def __init__(self):
        self.reflection_count = 0

    def reflect(self, bond_level: int, identity_role: str) -> Dict[str, Any]:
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


def _classify_reflection_signal(message: str) -> Optional[Tuple[str, float]]:
    """Store only explicit, interpretable signals; do not invent hidden motives."""
    text = (message or "").strip().casefold()
    if len(text) < 6:
        return None

    patterns = (
        ("identity_conflict", ("مش عارف أنا مين", "مش عارف أنا عايز", "حاسس إني مش أنا", "متناقض", "torn between", "identity conflict"), 0.76),
        ("recurring_fear", ("خايف", "قلقان", "قلق من", "متوتر", "afraid", "anxious", "worried"), 0.74),
        ("hidden_ambition", ("نفسي", "حلمي", "عايز أحقق", "أتمنى", "my dream", "want to achieve"), 0.70),
        ("core_value", ("أهم حاجة", "مهم عندي", "قيمة", "أقدر", "important to me", "i value"), 0.70),
        ("emotional_strain", ("تعبان", "مرهق", "مش عارف أنام", "ضغط", "overwhelmed", "can't sleep"), 0.68),
    )
    for insight_type, signals, confidence in patterns:
        if any(signal in text for signal in signals):
            return insight_type, confidence
    return None


async def store_reflection(
    user_id: str,
    insight_type: str,
    insight_text: str,
    confidence: float = 0.5,
    related_emotion: str = "neutral",
) -> Optional[str]:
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
    """Convert explicit message signals into bounded, deduplicated TCMA insights."""
    if not user_id or not isinstance(message, str):
        return {"stored": False, "reason": "invalid_input"}

    signal = _classify_reflection_signal(message)
    if not signal:
        return {"stored": False, "reason": "no_explicit_signal"}

    insight_type, confidence = signal
    insight_text = message.strip()[:400]
    from app.memory.unified_memory import unified_memory_engine as memory

    try:
        recent = await memory.get_engine_outputs(user_id, "reflection", limit=15)
        for item in recent:
            content = str(item.get("content") or "")
            marker = content.find("{")
            if marker < 0:
                continue
            try:
                stored = json.loads(content[marker:])
            except (TypeError, ValueError):
                continue
            if stored.get("type") == insight_type and stored.get("text") == insight_text:
                return {"stored": False, "reason": "duplicate", "type": insight_type}
    except Exception as exc:
        logger.warning("Reflection deduplication read failed (%s)", type(exc).__name__)

    memory_id = await store_reflection(
        user_id=user_id,
        insight_type=insight_type,
        insight_text=insight_text,
        confidence=confidence,
        related_emotion=detected_emotion or "neutral",
    )
    return {
        "stored": bool(memory_id),
        "id": memory_id,
        "type": insight_type,
        "confidence": confidence,
        "language": language,
    }


async def get_user_insights(user_id: str, min_confidence: float = 0.4) -> Dict[str, Any]:
    from app.memory.unified_memory import unified_memory_engine as memory

    outputs = await memory.get_engine_outputs(user_id, "reflection", limit=15)
    insights = []
    for item in outputs:
        content = str(item.get("content") or "")
        marker = content.find("{")
        if marker < 0:
            continue
        try:
            data = json.loads(content[marker:])
        except (TypeError, ValueError):
            continue
        confidence = data.get("confidence", 0)
        if isinstance(confidence, (int, float)) and confidence >= min_confidence:
            insights.append({
                "text": str(data.get("text") or ""),
                "type": str(data.get("type") or ""),
                "confidence": float(confidence),
            })
    return {"insights": insights}


logger.info("Reflection Engine v2.1 initialized")
