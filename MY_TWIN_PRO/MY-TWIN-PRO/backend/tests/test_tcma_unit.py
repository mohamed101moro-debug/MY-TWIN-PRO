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
async def test_reflection_processor_stores_explicit_signals_and_deduplicates(monkeypatch):
    from app.memory.reflection import reflection_engine as module
    from app.memory.unified_memory import unified_memory_engine

    get_outputs = AsyncMock(return_value=[])
    store_output = AsyncMock(return_value="reflection-memory-1")
    monkeypatch.setattr(unified_memory_engine, "get_engine_outputs", get_outputs)
    monkeypatch.setattr(unified_memory_engine, "store_engine_output", store_output)

    message = "أنا تعبان من الشغل ومش عارف أنام"
    result = await module.process_message_for_reflections(
        "00000000-0000-4000-8000-00000000abcd",
        message,
        language="ar",
        detected_emotion="sadness",
    )
    assert result["stored"] is True
    assert result["type"] == "emotional_strain"
    store_output.assert_awaited_once()

    get_outputs.return_value = [{
        "content": '[ENGINE:reflection] {"type":"emotional_strain","text":"أنا تعبان من الشغل ومش عارف أنام","confidence":0.68}'
    }]
    duplicate = await module.process_message_for_reflections(
        "00000000-0000-4000-8000-00000000abcd",
        message,
        language="ar",
        detected_emotion="sadness",
    )
    assert duplicate["stored"] is False
    assert duplicate["reason"] == "duplicate"
    store_output.assert_awaited_once()
