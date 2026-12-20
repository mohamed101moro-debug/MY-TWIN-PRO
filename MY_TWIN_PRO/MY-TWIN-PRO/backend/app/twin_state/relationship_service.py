"""
Relationship Service v5.0 – خدمة العلاقات مع AI Intent Detection محسن
========================================================================
- AI Intent Detection مع Prompt متطور يشمل الأمثلة والسياقات
- Fallback على القواعد
- تكامل مع TCMA Relationship Memory
"""
import logging
from typing import Dict, Any, Optional, Tuple

logger = logging.getLogger("relationship_service")

try:
    from app.memory.relationship.relationship_memory import (
        get_relationship_context_for_response, store_relationship_snapshot,
    )
    TCMA_RELATIONSHIP_AVAILABLE = True
except ImportError:
    TCMA_RELATIONSHIP_AVAILABLE = False

try:
    from app.memory.relationship.attachment_model import detect_attachment_style
    TCMA_ATTACHMENT_AVAILABLE = True
except ImportError:
    TCMA_ATTACHMENT_AVAILABLE = False

try:
    from app.infrastructure.database.supabase_client import get_db
    DB_AVAILABLE = True
except ImportError:
    DB_AVAILABLE = False

STAGES = {
    "stranger": {"min": 0, "max": 20, "label_ar": "غريب", "label_en": "Stranger"},
    "familiar": {"min": 20, "max": 40, "label_ar": "مألوف", "label_en": "Familiar"},
    "friend": {"min": 40, "max": 60, "label_ar": "صديق", "label_en": "Friend"},
    "close_friend": {"min": 60, "max": 80, "label_ar": "صديق مقرب", "label_en": "Close Friend"},
    "trusted_companion": {"min": 80, "max": 95, "label_ar": "رفيق موثوق", "label_en": "Trusted Companion"},
    "soul_twin": {"min": 95, "max": 100, "label_ar": "توأم روح", "label_en": "Soul Twin"},
}

QUICK_INTENT = {
    "ar": {
        "greeting": ["مرحبا","اهلا","صباح الخير","هاي"],
        "gratitude": ["شكرا","تسلم","ممنون"],
        "goodbye": ["مع السلامة","باي","سلام"],
        "self_reflection": ["أنا مش قادر","عندي مشكلة","محتار","خايف"],
        "goal_setting": ["هدف","أخطط","نفسي أحقق"],
    },
    "en": {
        "greeting": ["hello","hi","good morning"],
        "gratitude": ["thank you","thanks"],
        "goodbye": ["bye","see you"],
        "self_reflection": ["i can't","i'm scared","i'm confused"],
        "goal_setting": ["goal","plan","i want to achieve"],
    },
}

def _stage_for_bond(value: float) -> str:
    score = max(0.0, min(100.0, float(value)))
    for stage, limits in STAGES.items():
        if limits["min"] <= score < limits["max"]:
            return stage
    return "soul_twin" if score >= 95 else "stranger"


async def load(user_id: str) -> Dict[str, Any]:
    """Read the latest owner-scoped relationship snapshot; no invented friend default."""
    if not DB_AVAILABLE:
        raise RuntimeError("relationship_state_unavailable")
    try:
        result = get_db().table("relationship_memory").select(
            "trust,openness,attachment,comfort,bond_level,stage,interaction_count,created_at"
        ).eq("user_id", user_id).order("created_at", desc=True).limit(1).execute()
        rows = getattr(result, "data", None) or []
        if not rows:
            return {
                "trust": 0.0, "openness": 0.0, "attachment": 0.0,
                "comfort": 0.0, "stage": "stranger", "bond_level": 0.0,
                "interaction_count": 0,
            }
        row = rows[0]
        trust = max(0.0, min(100.0, float(row.get("trust", 0) or 0)))
        stage = row.get("stage")
        if stage not in STAGES:
            stage = _stage_for_bond(trust)
        return {
            "trust": trust,
            "openness": max(0.0, min(100.0, float(row.get("openness", 0) or 0))),
            "attachment": max(0.0, min(100.0, float(row.get("attachment", 0) or 0))),
            "comfort": max(0.0, min(100.0, float(row.get("comfort", 0) or 0))),
            "stage": stage,
            "bond_level": max(0.0, min(100.0, float(row.get("bond_level", trust) or trust))),
            "interaction_count": max(0, int(row.get("interaction_count", 0) or 0)),
        }
    except Exception as exc:
        logger.error("Relationship state read failed (%s)", type(exc).__name__)
        raise RuntimeError("relationship_state_unavailable") from exc

async def update(user_id: str, emotion: Optional[Dict] = None, message: Optional[str] = None,
                 journey_phase: Optional[str] = None, attachment_style: Optional[str] = None) -> Optional[Dict[str, str]]:
    state = await load(user_id)
    if emotion:
        primary = str(emotion.get("primary", "neutral")).lower()
        try:
            intensity = max(0.0, min(1.0, float(emotion.get("intensity", 0.5))))
        except (TypeError, ValueError):
            intensity = 0.5
        effects = {"joy": 2, "sadness": 3, "fear": 2, "anger": -1}
        state["trust"] = max(0.0, min(100.0, float(state.get("trust", 0)) + effects.get(primary, 0) * intensity))
    state["interaction_count"] = state.get("interaction_count", 0) + 1
    state["bond_level"] = max(0.0, min(100.0, float(state.get("trust", 0))))
    state["stage"] = _stage_for_bond(state["bond_level"])
    if TCMA_RELATIONSHIP_AVAILABLE:
        dims = {
            "trust": state.get("trust", 0),
            "openness": state.get("openness", 0),
            "attachment": state.get("attachment", 0),
            "comfort": state.get("comfort", 0),
            "bond_level": state["bond_level"],
            "interaction_count": state["interaction_count"],
        }
        snapshot_id = await store_relationship_snapshot(user_id, dims, state["stage"])
        if not snapshot_id:
            raise RuntimeError("relationship_snapshot_write_failed")
    return {
        "trust": state["trust"],
        "bond_level": state["bond_level"],
        "stage": state["stage"],
    }

def detect_intent(message: str, lang: str = "ar") -> Tuple[str, float]:
    if not message: return "general", 0.0
    text = message.lower().strip()
    rules = QUICK_INTENT.get(lang, QUICK_INTENT["ar"])
    best, best_score = "general", 0.0
    for intent, keywords in rules.items():
        score = sum(1.0 / len(keywords) for kw in keywords if kw in text)
        if score > best_score:
            best_score = min(score, 1.0)
            best = intent
    return best, best_score

async def detect_intent_ai(message: str, lang: str = "ar") -> Tuple[str, float, str]:
    """اكتشاف النية باستخدام AI مع Prompt محسّن."""
    try:
        from app.infrastructure.ai.ai_gateway import ai_gateway

        # Prompt محسن يشمل أمثلة وسياقات
        prompt = f"""أنت محلل نوايا ذكي. حدد نية المستخدم من رسالته. أعد فقط JSON صالحًا.

النوايا المحتملة:
- greeting: تحية وترحيب (مرحبا، صباح الخير)
- gratitude: شكر وامتنان (شكرا، تسلم)
- goodbye: وداع وإنهاء محادثة (باي، مع السلامة)
- self_reflection: تعبير عن مشاعر سلبية أو حيرة (أنا مش قادر، محتار، خايف، متضايق)
- goal_setting: تحديد أهداف أو خطط (هدف، نفسي أحقق، أخطط)
- question: سؤال مباشر (كيف، لماذا، متى، ما هو)
- complaint: شكوى أو تذمر (تعبت من، مش عارف، سيء)
- sharing: مشاركة معلومات أو أحداث شخصية (حصل معي، اليوم عملت، اشتريت)
- general: غير ذلك

أمثلة:
- "مرحبا كيفك" → intent: greeting, confidence: 0.95
- "شكرا على مساعدتك" → intent: gratitude, confidence: 0.92
- "أنا مش قادر أكمل في الشغل ده" → intent: self_reflection, confidence: 0.88
- "عايز أتعلم لغة جديدة" → intent: goal_setting, confidence: 0.85
- "إيه رأيك في المشروع الجديد؟" → intent: question, confidence: 0.90
- "تعبت من الزحمة كل يوم" → intent: complaint, confidence: 0.87
- "النهاردة قابلت صديق قديم" → intent: sharing, confidence: 0.83

الرسالة: {message[:300]}

أعد JSON بهذا الشكل فقط:
{{"intent": "...", "confidence": 0.XX, "reasoning": "..."}}"""
        response = await ai_gateway.generate(prompt, max_tokens=150)
        import json
        start = response.find('{')
        end = response.rfind('}') + 1
        if start >= 0 and end > start:
            data = json.loads(response[start:end])
            return data.get("intent", "general"), data.get("confidence", 0.5), data.get("reasoning", "")
    except Exception as e:
        logger.debug(f"AI intent detection failed: {e}")

    intent, confidence = detect_intent(message, lang)
    return intent, confidence, "rule-based fallback"

logger.info("✅ Relationship Service v5.0 initialized with enhanced AI intent detection")
