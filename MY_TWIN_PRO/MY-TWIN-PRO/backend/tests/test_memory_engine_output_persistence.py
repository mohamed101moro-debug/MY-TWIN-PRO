import json
from types import SimpleNamespace

import pytest

from app.memory import unified_memory


class EngineQuery:
    def __init__(self, database):
        self.database = database
        self.filters = []
        self.sort_key = None
        self.sort_desc = False
        self.max_rows = None
        self.pending = None

    def insert(self, payload):
        self.pending = dict(payload)
        return self

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def order(self, key, desc=False):
        self.sort_key, self.sort_desc = key, desc
        return self

    def limit(self, value):
        self.max_rows = value
        return self

    def execute(self):
        if self.pending is not None:
            row = dict(self.pending)
            row["id"] = "engine-row"
            self.database.rows.append(row)
            return SimpleNamespace(data=[row])
        rows = [
            row for row in self.database.rows
            if all(row.get(key) == value for key, value in self.filters)
        ]
        if self.sort_key:
            rows.sort(
                key=lambda row: row.get(self.sort_key) or "",
                reverse=self.sort_desc,
            )
        if self.max_rows is not None:
            rows = rows[:self.max_rows]
        return SimpleNamespace(data=rows)


class EngineDatabase:
    def __init__(self):
        self.rows = []

    def table(self, _name):
        return EngineQuery(self)


@pytest.mark.asyncio
async def test_engine_output_payload_is_not_truncated_and_remains_namespace_scoped(monkeypatch):
    database = EngineDatabase()
    monkeypatch.setattr(unified_memory, "DB_AVAILABLE", True)
    monkeypatch.setattr(unified_memory, "get_db", lambda: database)
    output = {"summary": "x" * 1800, "kind": "reflection"}

    stored_id = await unified_memory.unified_memory_engine.store_engine_output(
        "user-a", "reflection", output
    )
    assert stored_id == "engine-row"

    own = await unified_memory.unified_memory_engine.get_engine_outputs("user-a", "reflection")
    foreign = await unified_memory.unified_memory_engine.get_engine_outputs("user-b", "reflection")

    assert json.loads(own["memories"][0]["content"]) == output
    assert len(own["memories"][0]["content"]) > 500
    assert foreign["memories"] == []
