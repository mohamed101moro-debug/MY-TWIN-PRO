"""Regression tests for feature adapters backed by the canonical TCMA table."""
from types import SimpleNamespace

import pytest

from app.memory import unified_memory


class MemoryQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = []
        self.max_rows = None
        self.sort_key = None
        self.sort_desc = False
        self.pending_upsert = None

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.filters.append((key, "eq", value))
        return self

    def neq(self, key, value):
        self.filters.append((key, "neq", value))
        return self

    def order(self, key, desc=False):
        self.sort_key = key
        self.sort_desc = desc
        return self

    def limit(self, value):
        self.max_rows = value
        return self

    def upsert(self, payload, on_conflict="id"):
        self.pending_upsert = dict(payload)
        self.conflict_key = on_conflict
        return self

    def execute(self):
        if self.pending_upsert is not None:
            key = self.conflict_key
            existing = next(
                (row for row in self.rows if row.get(key) == self.pending_upsert.get(key)),
                None,
            )
            if existing is None:
                self.rows.append(self.pending_upsert)
            else:
                existing.update(self.pending_upsert)
            return SimpleNamespace(data=[self.pending_upsert])

        result = list(self.rows)
        for key, operator, value in self.filters:
            if operator == "eq":
                result = [row for row in result if row.get(key) == value]
            elif operator == "neq":
                result = [row for row in result if row.get(key) != value]
        if self.sort_key:
            result.sort(
                key=lambda row: row.get(self.sort_key) or "",
                reverse=self.sort_desc,
            )
        if self.max_rows is not None:
            result = result[:self.max_rows]
        return SimpleNamespace(data=result, count=len(result))


class MemoryDatabase:
    def __init__(self):
        self.rows = []

    def table(self, _name):
        return MemoryQuery(self.rows)


@pytest.fixture
def memory_db(monkeypatch):
    db = MemoryDatabase()
    monkeypatch.setattr(unified_memory, "DB_AVAILABLE", True)
    monkeypatch.setattr(unified_memory, "get_db", lambda: db)
    return db


@pytest.mark.asyncio
async def test_feature_entity_snapshot_round_trips_with_owner_scope(memory_db):
    owner_a = "00000000-0000-4000-8000-00000000000a"
    owner_b = "00000000-0000-4000-8000-00000000000b"
    entity_id = f"{owner_a}_business-plan"

    stored = await unified_memory.unified_memory_engine.store_entity(
        "business_project",
        entity_id,
        {"user_id": owner_a, "name": "Synthetic project", "status": "active"},
    )
    assert stored

    restored = await unified_memory.unified_memory_engine.get_entity(
        "business_project", entity_id
    )
    assert restored["name"] == "Synthetic project"
    assert restored["user_id"] == owner_a

    # An entity key belonging to another owner cannot resolve this owner's row.
    foreign = await unified_memory.unified_memory_engine.get_entity(
        "business_project", f"{owner_b}_business-plan"
    )
    assert foreign is None


@pytest.mark.asyncio
async def test_collection_snapshots_append_instead_of_overwriting(memory_db):
    user_id = "00000000-0000-4000-8000-00000000000c"

    first = await unified_memory.unified_memory_engine.store_entity(
        "reflection_insights", user_id,
        {"user_id": user_id, "insight": "first"},
    )
    second = await unified_memory.unified_memory_engine.store_entity(
        "reflection_insights", user_id,
        {"user_id": user_id, "insight": "second"},
    )

    assert first and second and first != second
    restored = await unified_memory.unified_memory_engine.get_entity_list(
        "reflection_insights", user_id
    )
    assert {item["insight"] for item in restored} == {"first", "second"}


@pytest.mark.asyncio
async def test_append_to_list_is_persistent_and_owner_scoped(memory_db):
    owner_a = "00000000-0000-4000-8000-00000000000d"
    owner_b = "00000000-0000-4000-8000-00000000000e"

    assert await unified_memory.unified_memory_engine.append_to_list(
        "learning_history", owner_a, {"concept": "algebra"}
    )
    assert await unified_memory.unified_memory_engine.append_to_list(
        "learning_history", owner_a, {"concept": "geometry"}
    )
    assert await unified_memory.unified_memory_engine.append_to_list(
        "learning_history", owner_b, {"concept": "private"}
    )

    owner_a_history = await unified_memory.unified_memory_engine.get_entity_list(
        "learning_history", owner_a
    )
    assert {item["concept"] for item in owner_a_history} == {"algebra", "geometry"}
    assert all(item["concept"] != "private" for item in owner_a_history)
