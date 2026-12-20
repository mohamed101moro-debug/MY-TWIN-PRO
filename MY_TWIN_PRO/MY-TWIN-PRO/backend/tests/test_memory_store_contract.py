import json
from types import SimpleNamespace

import pytest

from app.memory import unified_memory


class FakeTable:
    def __init__(self, rows):
        self.rows = rows
        self.payload = None

    def insert(self, payload):
        self.payload = payload
        return self

    def execute(self):
        return SimpleNamespace(data=self.rows)


class FakeDatabase:
    def __init__(self, rows):
        self.table_instance = FakeTable(rows)
        self.table_name = None

    def table(self, name):
        self.table_name = name
        return self.table_instance


@pytest.mark.asyncio
async def test_store_persists_frontend_memory_category(monkeypatch):
    database = FakeDatabase([{"id": "memory-123"}])
    monkeypatch.setattr(unified_memory, "DB_AVAILABLE", True)
    monkeypatch.setattr(unified_memory, "get_db", lambda: database)

    memory_id = await unified_memory.unified_memory_engine.store(
        user_id="00000000-0000-4000-8000-000000000001",
        content="A meaningful user memory",
        reply="A useful response from MyTwin",
        emotion="neutral",
        importance=70,
        lang="ar",
        category="learning",
        related_to=["person:mimi", "goal:continuity"],
    )

    assert memory_id == "memory-123"
    assert database.table_name == "emotional_memory"
    assert database.table_instance.payload["arabic_category"] == "learning"
    assert database.table_instance.payload["importance"] == 70
    stored_context = json.loads(database.table_instance.payload["cultural_context"])
    assert stored_context["assistant_reply"] == "A useful response from MyTwin"
    assert stored_context["language"] == "ar"
    assert stored_context["related_to"] == ["person:mimi", "goal:continuity"]


@pytest.mark.asyncio
async def test_store_returns_empty_id_when_database_does_not_confirm_insert(monkeypatch):
    database = FakeDatabase([])
    monkeypatch.setattr(unified_memory, "DB_AVAILABLE", True)
    monkeypatch.setattr(unified_memory, "get_db", lambda: database)

    memory_id = await unified_memory.unified_memory_engine.store(
        user_id="00000000-0000-4000-8000-000000000001",
        content="A memory without a confirmed insert",
        reply="",
        category="event",
    )

    assert memory_id == ""
