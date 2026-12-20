"""Pure TCMA unit tests; no external database or AI credentials required."""
from unittest.mock import AsyncMock

import pytest


def test_arabic_context_analysis_detects_implicit_distress():
    from app.memory.emotional.emotional_memory import analyze_arabic_context
    result = analyze_arabic_context("الحمد لله على كل حال", ["أنا تعبان من الشغل", "الضغوط كتير"])
    assert result["real_emotion"] in {"sadness", "fear"}
    assert result["confidence"] > 0.5


def test_direct_arabic_emotion_detection():
    from app.memory.emotional.emotional_memory import detect_direct_emotion_arabic
    assert detect_direct_emotion_arabic("أنا حزين اليوم") == "sadness"
    assert detect_direct_emotion_arabic("أنا مبسوط جداً") == "joy"
    assert detect_direct_emotion_arabic("أنا قلقان من بكرة") == "fear"


def test_arabic_trigger_extraction():
    from app.memory.emotional.emotional_memory import extract_trigger
    assert extract_trigger("أنا قلقان على فلوسي") == "money"
    assert extract_trigger("الشغل متعب جداً") == "work"


def test_reflection_engine_produces_structured_reflection():
    from app.memory.reflection.reflection_engine import reflection_engine
    result = reflection_engine.reflect(bond_level=85, identity_role="friend")
    assert result["thought"]
    assert result["insight"]
    assert isinstance(result["should_evolve"], bool)
    assert result["evolution_direction"] == "deepening_connection"


@pytest.mark.asyncio
async def test_store_reflection_returns_persisted_memory_id(monkeypatch):
    from app.memory.unified_memory import unified_memory_engine
    from app.memory.reflection.reflection_engine import store_reflection
    persist = AsyncMock(return_value="reflection-memory-1")
    monkeypatch.setattr(unified_memory_engine, "store_engine_output", persist)
    result = await store_reflection("test-user", "learning", "The user is learning Python", confidence=0.9)
    assert result == "reflection-memory-1"
    persist.assert_awaited_once()


@pytest.mark.asyncio
async def test_process_message_for_reflections_persists_distress_signal(monkeypatch):
    from app.memory.unified_memory import unified_memory_engine
    from app.memory.reflection.reflection_engine import process_message_for_reflections

    persist = AsyncMock(return_value="reflection-memory-2")
    monkeypatch.setattr(unified_memory_engine, "store_engine_output", persist)

    result = await process_message_for_reflections(
        user_id="unit-user",
        message="أنا تعبان من الشغل ومش عارف أنام",
        language="ar",
        detected_emotion="sadness",
    )

    assert result["stored"] is True
    assert result["insight_id"] == "reflection-memory-2"
    assert result["insight_type"] == "emotional_pattern"
    persist.assert_awaited_once()


@pytest.mark.asyncio
async def test_process_message_for_reflections_fails_closed_without_signal(monkeypatch):
    from app.memory.unified_memory import unified_memory_engine
    from app.memory.reflection.reflection_engine import process_message_for_reflections

    persist = AsyncMock(return_value="should-not-be-written")
    monkeypatch.setattr(unified_memory_engine, "store_engine_output", persist)

    empty = await process_message_for_reflections("unit-user", "   ")
    neutral = await process_message_for_reflections("unit-user", "رسالة عادية بلا إشارة")

    assert empty["stored"] is False
    assert empty["reason"] == "empty_message"
    assert neutral["stored"] is False
    assert neutral["reason"] == "no_reflection_signal"
    persist.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_user_insights_reads_only_valid_confident_engine_outputs(monkeypatch):
    from app.memory.unified_memory import unified_memory_engine
    from app.memory.reflection.reflection_engine import get_user_insights

    read = AsyncMock(return_value=[
        {"content": '[ENGINE:reflection] {"type":"core_value","text":"الأسرة مهمة","confidence":0.8}'},
        {"content": '[ENGINE:reflection] {"type":"low_confidence","text":"غير مؤكد","confidence":0.2}'},
        {"content": "malformed payload"},
    ])
    monkeypatch.setattr(unified_memory_engine, "get_engine_outputs", read)

    result = await get_user_insights("unit-user", min_confidence=0.5)

    assert result["insights"] == [
        {"text": "الأسرة مهمة", "type": "core_value", "confidence": 0.8}
    ]
    read.assert_awaited_once_with("unit-user", "reflection", limit=15)
