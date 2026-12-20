"""Current TCMA memory contracts; deterministic and isolated from Supabase."""
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.memory.importance_engine import compute_importance
from app.memory import unified_memory


class _Query:
    def __init__(self, rows):
        self.rows = rows
        self.filters = {}
        self.max_rows = None

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.filters[key] = value
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, value):
        self.max_rows = value
        return self

    def execute(self):
        rows = [
            row for row in self.rows
            if all(row.get(key) == value for key, value in self.filters.items())
        ]
        if self.max_rows is not None:
            rows = rows[:self.max_rows]
        return SimpleNamespace(data=rows, count=len(rows))


class _Database:
    def __init__(self, rows):
        self.rows = rows

    def table(self, _name):
        return _Query(self.rows)


def test_importance_engine_preserves_transformative_events():
    score = compute_importance(
        "حققت هدفي لأول مرة وتخرجت",
        "هذا إنجاز مهم",
        emotion="joy",
        intensity=0.9,
    )
    assert score >= 85


def test_importance_engine_clamps_output_to_valid_range():
    score = compute_importance("حديث عادي", "", emotion="unknown", intensity=100)
    assert 5 <= score <= 100


@pytest.mark.asyncio
async def test_unified_memory_retrieval_is_scoped_to_requested_user(monkeypatch):
    rows = [
        {
            "id": "a1", "user_id": "user-a", "expressed_text": "ذكرى أ",
            "real_emotion": "neutral", "importance": 80,
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
        {
            "id": "b1", "user_id": "user-b", "expressed_text": "private user b",
            "real_emotion": "neutral", "importance": 99,
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
    ]
    monkeypatch.setattr(unified_memory, "DB_AVAILABLE", True)
    monkeypatch.setattr(unified_memory, "get_db", lambda: _Database(rows))

    result = await unified_memory.UnifiedMemoryEngine().retrieve("user-a", "ذكرى", limit=10)

    assert result["count"] == 1
    assert [item["id"] for item in result["memories"]] == ["a1"]
    assert all("user-b" not in item["content"] for item in result["memories"])


@pytest.mark.asyncio
async def test_engine_memory_reads_are_scoped_by_user_and_engine(monkeypatch):
    rows = [
        {
            "id": "a1", "user_id": "user-a", "arabic_category": "dreams",
            "expressed_text": "dream A", "real_emotion": "neutral",
            "importance": 40, "created_at": datetime.now(timezone.utc).isoformat(),
        },
        {
            "id": "a2", "user_id": "user-a", "arabic_category": "study",
            "expressed_text": "study A", "real_emotion": "neutral",
            "importance": 40, "created_at": datetime.now(timezone.utc).isoformat(),
        },
        {
            "id": "b1", "user_id": "user-b", "arabic_category": "dreams",
            "expressed_text": "dream B private", "real_emotion": "neutral",
            "importance": 40, "created_at": datetime.now(timezone.utc).isoformat(),
        },
    ]
    monkeypatch.setattr(unified_memory, "DB_AVAILABLE", True)
    monkeypatch.setattr(unified_memory, "get_db", lambda: _Database(rows))

    result = await unified_memory.UnifiedMemoryEngine().get_engine_outputs(
        "user-a", "dreams", limit=10, strict=True
    )

    assert [item["id"] for item in result] == ["a1"]
    assert all("private" not in item["content"] for item in result)


@pytest.mark.asyncio
async def test_capability_memory_reads_are_scoped_by_owner_and_capability(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    rows = [
        {
            "id": "study-a", "user_id": "user-a", "arabic_category": "study",
            "expressed_text": "study memory", "real_emotion": "neutral",
            "importance": 60, "created_at": now,
        },
        {
            "id": "dream-a", "user_id": "user-a", "arabic_category": "dreams",
            "expressed_text": "dream memory", "real_emotion": "neutral",
            "importance": 80, "created_at": now,
        },
        {
            "id": "study-b", "user_id": "user-b", "arabic_category": "study",
            "expressed_text": "private study memory", "real_emotion": "neutral",
            "importance": 99, "created_at": now,
        },
    ]

    class CapabilityQuery(_Query):
        def gte(self, key, value):
            self.filters[key] = ("gte", value)
            return self

        def execute(self):
            result = []
            for row in self.rows:
                matches = True
                for key, expected in self.filters.items():
                    if isinstance(expected, tuple) and expected[0] == "gte":
                        matches = matches and str(row.get(key) or "") >= expected[1]
                    else:
                        matches = matches and row.get(key) == expected
                if matches:
                    result.append(row)
            if self.max_rows is not None:
                result = result[:self.max_rows]
            return SimpleNamespace(data=result, count=len(result))

    class CapabilityDatabase:
        def __init__(self, rows):
            self.rows = rows
            self.query = None

        def table(self, _name):
            self.query = CapabilityQuery(self.rows)
            return self.query

    database = CapabilityDatabase(rows)
    monkeypatch.setattr(unified_memory, "DB_AVAILABLE", True)
    monkeypatch.setattr(unified_memory, "get_db", lambda: database)

    async def no_expiry(_user_id, _db):
        return 999

    from app.features.economy import tier_gate
    monkeypatch.setattr(tier_gate, "memory_days", no_expiry)

    result = await unified_memory.UnifiedMemoryEngine().get_capability_memories(
        "user-a", "study", limit=10
    )

    assert [item["id"] for item in result] == ["study-a"]
    assert database.query.filters["user_id"] == "user-a"
    assert database.query.filters["arabic_category"] == "study"

@pytest.mark.asyncio
async def test_unified_memory_retrieval_restores_assistant_reply_and_related_context(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    rows = [{
        "id": "pair-1",
        "user_id": "user-a",
        "expressed_text": "I finished my goal",
        "real_emotion": "joy",
        "importance": 85,
        "created_at": now,
        "cultural_context": json.dumps({
            "assistant_reply": "I remember that milestone.",
            "language": "en",
            "related_to": ["goal:one"],
        }),
    }]
    monkeypatch.setattr(unified_memory, "DB_AVAILABLE", True)
    monkeypatch.setattr(unified_memory, "get_db", lambda: _Database(rows))

    async def no_expiry(_user_id, _db):
        return 999

    from app.features.economy import tier_gate
    monkeypatch.setattr(tier_gate, "memory_days", no_expiry)

    result = await unified_memory.UnifiedMemoryEngine().retrieve("user-a", "goal", limit=5)

    assert result["memories"][0]["assistant_reply"] == "I remember that milestone."
    assert result["memories"][0]["related_to"] == ["goal:one"]
    assert result["memories"][0]["language"] == "en"
