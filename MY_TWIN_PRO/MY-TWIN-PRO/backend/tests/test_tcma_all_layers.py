"""
اختبارات TCMA – جميع الطبقات
===============================
Emotional, Reflection, Identity, Memory Graph, PersonNode, Archive, Retrieval
"""
import pytest
import asyncio
import uuid

class TestEmotionalMemory:
    """الطبقة 4: الذاكرة العاطفية"""

    def test_arabic_context_analysis(self):
        """تحليل السياق العربي – الحزن المقنع"""
        from app.memory.emotional.emotional_memory import analyze_arabic_context
        result = analyze_arabic_context(
            "الحمد لله على كل حال",
            ["أنا تعبان من الشغل", "الضغوط كتير"]
        )
        assert result["real_emotion"] in ["sadness", "fear"]
        assert result["confidence"] > 0.5

    def test_direct_emotion_detection(self):
        """كشف العاطفة المباشرة"""
        from app.memory.emotional.emotional_memory import detect_direct_emotion_arabic
        assert detect_direct_emotion_arabic("أنا حزين اليوم") == "sadness"
        assert detect_direct_emotion_arabic("أنا مبسوط جداً") == "joy"
        assert detect_direct_emotion_arabic("أنا قلقان من بكرة") == "fear"

    def test_trigger_extraction(self):
        """استخراج المحفز العاطفي"""
        from app.memory.emotional.emotional_memory import extract_trigger
        assert extract_trigger("أنا قلقان على فلوسي") == "money"
        assert extract_trigger("الشغل متعب جداً") == "work"

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_store_and_retrieve(self, test_user_id, test_message_ar, sample_emotion):
        """تخزين واسترجاع ذاكرة عاطفية"""
        from app.memory.emotional.emotional_memory import store_emotional_memory, get_emotional_patterns
        result = await store_emotional_memory(
            user_id=test_user_id,
            expressed_text=test_message_ar,
            detected_emotion=sample_emotion,
            trigger="test"
        )
        assert result.get("id") is not None

        patterns = await get_emotional_patterns(test_user_id, days=1)
        assert "dominant_emotion" in patterns

class TestReflectionEngine:
    """الطبقة 8: الاستنتاجات"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_store_reflection(self, test_user_id):
        """تخزين استنتاج"""
        from app.memory.reflection.reflection_engine import store_reflection
        ref_id = await store_reflection(
            user_id=test_user_id,
            insight_type="test",
            insight_text="هذا اختبار استنتاج",
            confidence=0.8
        )
        assert ref_id is not None

    def test_reflection_engine_exposes_current_reflect_contract(self):
        from app.memory.reflection.reflection_engine import reflection_engine
        result = reflection_engine.reflect(bond_level=75, identity_role="friend")
        assert result["thought"]
        assert result["insight"]
        assert "should_evolve" in result

class TestIdentityModel:
    """الطبقة 9: نموذج الهوية"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_build_and_retrieve_identity(self, test_user_id):
        """بناء واسترجاع الهوية"""
        from app.memory.identity.identity_model import build_identity_model, get_identity
        await build_identity_model(
            user_id=test_user_id,
            self_view="طموح ومجتهد",
            traits=["طموح", "صبور"],
            family_role="الابن الأكبر",
            social_role="المسؤول",
            religious_identity="روحاني",
            cultural_conflicts=["العمل والعائلة"],
            core_values=["العائلة", "التعليم"],
            source_message="أنا شخص طموح"
        )
        identity = await get_identity(test_user_id)
        assert identity is not None
        assert identity.get("self_view") == "طموح ومجتهد"
        assert identity.get("social_role") == "المسؤول"
        assert identity.get("cultural_conflicts") == ["العمل والعائلة"]

class TestMemoryGraph:
    """الطبقة 11: الرسم البياني للذاكرة"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_create_edge(self, test_user_id):
        """إنشاء حافة بين ذكرَيين"""
        from app.memory.graph.memory_graph import create_edge
        edge_id = await create_edge(
            user_id=test_user_id,
            source_id="mem_001",
            source_type="emotional_memory",
            target_id="person_001",
            target_type="person_node",
            relation_type="involves_person",
            weight=1.0
        )
        assert edge_id is not None

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_get_connected(self, test_user_id):
        """استرجاع الذكريات المترابطة"""
        from app.memory.graph.memory_graph import get_connected_memories
        edges = await get_connected_memories(test_user_id, "mem_001", depth=1)
        assert isinstance(edges, list)

class TestMemoryRetriever:
    """محرك الاسترجاع"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_retrieve_context(self, test_user_id):
        """استرجاع السياق من كل الطبقات"""
        from app.memory.retrieval.memory_retriever import retrieve_full_context
        context = await retrieve_full_context(test_user_id, "اختبار")
        assert isinstance(context, dict)
        assert "context_text" in context



    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_person_and_graph_nodes_are_owner_scoped(self, test_user_id):
        from app.infrastructure.database.supabase_client import get_db
        from app.memory.relationship.person_node import get_or_create_person, link_emotion_to_person
        from app.memory.graph.memory_graph import ensure_node

        other_user_id = str(uuid.uuid4())
        db = get_db()
        db.table("profiles").insert({"id": other_user_id, "status": "active"}).execute()
        try:
            person = await get_or_create_person(
                user_id=other_user_id,
                name="synthetic-foreign-person",
                relationship_type="friend",
            )
            assert person.get("id")

            # A different owner cannot attach emotion to or mutate that person.
            assert await link_emotion_to_person(
                test_user_id, person["id"], "joy"
            ) is False

            # Identical external memory identifiers must resolve to separate
            # owner-scoped graph nodes.
            node_a = await ensure_node("same-memory-id", "test", test_user_id)
            node_b = await ensure_node("same-memory-id", "test", other_user_id)
            assert node_a and node_b and node_a != node_b
        finally:
            db.table("profiles").delete().eq("id", other_user_id).execute()

class TestRelationshipMemory:
    """Relationship snapshots must match the live schema."""

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_store_relationship_snapshot(self, test_user_id):
        from app.memory.relationship.relationship_memory import store_relationship_snapshot

        snapshot_id = await store_relationship_snapshot(
            user_id=test_user_id,
            dimensions={"trust": 72, "openness": 65, "attachment": 50, "comfort": 70},
            stage="growing",
            close_circle=[{"name": "synthetic-person", "relationship_type": "friend"}],
            sensitive_topics=["synthetic-test-topic"],
        )
        assert snapshot_id
