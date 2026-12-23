"""Unified tool registry with explicit risk, capability, and approval metadata."""
import logging
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)
ALL_TIERS = ["free", "plus", "premium", "pro", "yearly"]


class ToolRegistry:
    _tools: Dict[str, Dict[str, Any]] = {}

    @classmethod
    def register(
        cls,
        name: str,
        func: Callable,
        priority: int = 5,
        cost: int = 1,
        category: str = "general",
        description: str = "",
        *,
        risk_level: str = "critical",
        requires_approval: bool = True,
        capabilities: Optional[List[str]] = None,
        side_effects: bool = True,
        allowed_tiers: Optional[List[str]] = None,
        enabled: bool = True,
    ) -> None:
        metadata = {
            "function": func,
            "priority": priority,
            "cost": cost,
            "category": category,
            "description": description,
            "risk_level": risk_level,
            "requires_approval": requires_approval,
            "capabilities": list(capabilities or []),
            "side_effects": side_effects,
            "allowed_tiers": list(allowed_tiers or ALL_TIERS),
            "enabled": enabled,
        }
        cls._tools[name] = metadata
        try:
            from app.features.tools.capability_registry import CapabilityRegistry
            CapabilityRegistry.register(name, func, {
                **{key: value for key, value in metadata.items() if key != "function"},
                "when_to_use": description,
                "confidence": 80,
                "latency_ms": 1000,
            })
        except Exception as exc:
            logger.warning("Capability registry sync failed for %s (%s)", name, type(exc).__name__)

    @classmethod
    def get_tool(cls, name: str) -> Optional[Callable]:
        tool = cls._tools.get(name)
        return tool.get("function") if tool else None

    @classmethod
    def get_metadata(cls, name: str) -> Dict[str, Any]:
        tool = cls._tools.get(name)
        if not tool:
            return {}
        return {key: value for key, value in tool.items() if key != "function"}

    @classmethod
    def list_tools(cls) -> List[str]:
        return [name for name, metadata in cls._tools.items() if metadata.get("enabled") is True]

    @classmethod
    def get_all(cls) -> Dict[str, Dict[str, Any]]:
        return {
            name: {**metadata, "capabilities": list(metadata.get("capabilities", []))}
            for name, metadata in cls._tools.items()
        }


async def tool_emotional_state(user_id: str, query: str = "") -> str:
    try:
        from app.memory.emotional.emotional_memory import get_emotional_state_for_response
        state = await get_emotional_state_for_response(user_id, "")
        return f"الحالة العاطفية: {state.get('current_emotion', 'محايد')}"
    except Exception as exc:
        logger.warning("emotional_state tool failed (%s)", type(exc).__name__)
        return "تعذر استرجاع الحالة العاطفية حاليًا."


async def tool_user_identity(user_id: str, query: str = "") -> str:
    try:
        from app.memory.identity.identity_model import get_identity
        identity = await get_identity(user_id)
        return f"هوية المستخدم: {identity.get('self_view', 'غير معروف')}"
    except Exception as exc:
        logger.warning("user_identity tool failed (%s)", type(exc).__name__)
        return "تعذر استرجاع الهوية حاليًا."


async def tool_reflections(user_id: str, query: str = "") -> str:
    try:
        from app.memory.reflection.reflection_engine import get_user_insights
        insights = await get_user_insights(user_id, min_confidence=0.6)
        return f"استنتاجات: {insights.get('summary', 'لا يوجد')}"
    except Exception as exc:
        logger.warning("reflections tool failed (%s)", type(exc).__name__)
        return "تعذر استرجاع الاستنتاجات حاليًا."


async def tool_study_session(user_id: str, query: str = "") -> str:
    try:
        from app.features.study.athena_orchestrator import athena
        result = await athena.start_study_session(user_id, query or "عام", "teen", "ar")
        return result.get("explanation", {}).get("simplified", "جاري الدراسة...")
    except Exception as exc:
        logger.warning("study tool failed (%s)", type(exc).__name__)
        return "تعذر بدء جلسة الدراسة حاليًا."


async def tool_business_idea(user_id: str, query: str = "") -> str:
    try:
        from app.features.business.growth_hive_orchestrator import growth_hive
        result = await growth_hive.generate_business_idea(user_id, 1000, query, "عام", "ar")
        return str(result.get("ideas", ""))[:500]
    except Exception as exc:
        logger.warning("business tool failed (%s)", type(exc).__name__)
        return "تعذر إنشاء فكرة المشروع حاليًا."


async def tool_code_generation(user_id: str, query: str = "") -> str:
    try:
        from app.features.code_lab.code_lab_orchestrator import code_lab
        result = await code_lab.review_code(user_id, query, "Python")
        return str(result)[:500]
    except Exception as exc:
        logger.warning("code tool failed (%s)", type(exc).__name__)
        return "تعذر مراجعة الكود حاليًا."


async def tool_life_coach(user_id: str, query: str = "") -> str:
    try:
        from app.features.life_coach.life_coach_orchestrator import life_coach
        result = await life_coach.full_session(user_id, query, "ar")
        return result.get("coach_reply", "أنا هنا لدعمك.")[:500]
    except Exception as exc:
        logger.warning("life_coach tool failed (%s)", type(exc).__name__)
        return "تعذر بدء جلسة الدعم حاليًا."


async def tool_dream_interpret(user_id: str, query: str = "") -> str:
    try:
        from app.features.dreams.dream_orchestrator import dream_orchestrator
        result = await dream_orchestrator.interpret(user_id, query, "ar")
        return result.get("data", {}).get("interpretation", "تعذر التفسير")[:500]
    except Exception as exc:
        logger.warning("dream tool failed (%s)", type(exc).__name__)
        return "تعذر تحليل الحلم حاليًا."


async def tool_proactive_recommendation(user_id: str, query: str = "") -> str:
    try:
        from app.core.unified_recommendation_engine import engine
        recs = await engine.get_daily_recommendation(user_id)
        return recs.get("recommendations", [{}])[0].get("message", "لا توجد توصيات")
    except Exception as exc:
        logger.warning("recommendation tool failed (%s)", type(exc).__name__)
        return "لا توجد توصيات متاحة حاليًا."


ToolRegistry.register("emotional_state", tool_emotional_state, 10, 1, "memory", "الحالة العاطفية", risk_level="low", requires_approval=False, capabilities=["memory.read"], side_effects=False)
ToolRegistry.register("user_identity", tool_user_identity, 9, 1, "memory", "هوية المستخدم", risk_level="low", requires_approval=False, capabilities=["memory.read"], side_effects=False)
ToolRegistry.register("reflections", tool_reflections, 8, 1, "memory", "الاستنتاجات", risk_level="low", requires_approval=False, capabilities=["memory.read"], side_effects=False)
ToolRegistry.register("study", tool_study_session, 8, 2, "study", "جلسة دراسة", risk_level="medium", requires_approval=False, capabilities=["study.session"], side_effects=True)
ToolRegistry.register("business", tool_business_idea, 7, 2, "business", "فكرة مشروع", risk_level="medium", requires_approval=False, capabilities=["business.generate"], side_effects=True)
ToolRegistry.register("code", tool_code_generation, 6, 3, "code_lab", "توليد كود", risk_level="medium", requires_approval=False, capabilities=["code.generate"], side_effects=False)
ToolRegistry.register("life_coach", tool_life_coach, 5, 2, "life_coach", "تدريب حياة", risk_level="medium", requires_approval=False, capabilities=["coaching.session"], side_effects=True, allowed_tiers=["plus", "premium", "pro", "yearly"])
ToolRegistry.register("dream", tool_dream_interpret, 4, 2, "dreams", "تفسير حلم", risk_level="medium", requires_approval=False, capabilities=["dream.analysis"], side_effects=True, allowed_tiers=["plus", "premium", "pro", "yearly"])
ToolRegistry.register("recommendation", tool_proactive_recommendation, 10, 1, "proactive", "توصية يومية", risk_level="low", requires_approval=False, capabilities=["recommendations.read"], side_effects=False)

logger.info("Tool Registry initialized: %s tools", len(ToolRegistry._tools))
