"""
اختبار تكامل TCMA الشامل
===========================
يتحقق من أن جميع طبقات الذاكرة تعمل معًا بسلاسة.
"""
import uuid

import pytest

pytestmark = pytest.mark.integration


class TestTCMAIntegration:
    """التحقق من عمل الذاكرة معًا."""

    @pytest.mark.asyncio
    async def test_full_memory_pipeline(self):
        """اختبار تدفق الذاكرة: مشاعر -> استنتاج -> هوية -> رسم بياني."""
        user_id = str(uuid.uuid4())

        # 1. الذاكرة العاطفية وتحليل السياق العربي.
        from app.memory.emotional.emotional_memory import (
            analyze_arabic_context,
            store_emotional_memory,
        )
        analysis = analyze_arabic_context(
            "الحمد لله على كل حال",
            ["أنا تعبان من الشغل", "الضغوط كتير"],
        )
        assert analysis["real_emotion"] in ["sadness", "fear"]

        emotion_result = await store_emotional_memory(
            user_id=user_id,
            expressed_text="الحمد لله على كل حال",
            detected_emotion={
                "primary": "sadness",
                "intensity": 0.8,
                "valence": -0.5,
            },
            trigger="test",
        )
        assert emotion_result.get("id")

        # 2. الاستنتاجات: تأكد من وجود عقد الرسالة والتخزين والاسترجاع.
        from app.memory.reflection.reflection_engine import (
            process_message_for_reflections,
            get_user_insights,
        )
        reflection_result = await process_message_for_reflections(
            user_id=user_id,
            message="أنا تعبان من الشغل ومش عارف أنام",
            language="ar",
            detected_emotion="sadness",
        )
        assert reflection_result.get("stored") is True
        insights = await get_user_insights(user_id, min_confidence=0.3)
        assert len(insights.get("insights", [])) > 0

        # 3. الهوية: user_id UUID لأن العمود في قاعدة البيانات من نوع uuid.
        from app.memory.identity.identity_model import (
            analyze_and_update_identity,
            get_identity,
        )
        await analyze_and_update_identity(
            user_id=user_id,
            message="أنا شخص طموح لكن خايف من الفشل",
            language="ar",
        )
        identity = await get_identity(user_id)
        assert identity.get("self_view") is not None

        # 4. الرسم البياني للذاكرة.
        from app.memory.graph.memory_graph import (
            auto_create_edges_from_memory,
            get_connected_memories,
        )
        await auto_create_edges_from_memory(
            user_id=user_id,
            memory_id=emotion_result["id"],
            memory_type="emotional_memory",
            memory_data=emotion_result,
        )
        edges = await get_connected_memories(
            user_id,
            emotion_result["id"],
            depth=1,
        )
        assert isinstance(edges, list)


@pytest.mark.asyncio
async def test_multi_feature_context():
    """اختبار عقد Cross-Feature Analyzer مع قاعدة اختبار معزولة."""
    user_id = str(uuid.uuid4())

    from app.core.cross_feature_analyzer import analyzer
    result = await analyzer.analyze(user_id)

    assert "cross_insights" in result
    assert isinstance(result["cross_insights"], list)
