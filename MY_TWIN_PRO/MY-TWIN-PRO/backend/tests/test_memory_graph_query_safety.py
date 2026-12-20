from types import SimpleNamespace

import pytest

from app.memory.graph import memory_graph


class SafeGraphQuery:
    def __init__(self, database):
        self.database = database
        self.filters = []

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def limit(self, _value):
        return self

    def in_(self, key, values):
        self.filters.append((key, list(values)))
        return self

    def execute(self):
        self.database.calls.append(list(self.filters))
        return SimpleNamespace(data=[])


class SafeGraphDatabase:
    def __init__(self):
        self.calls = []

    def table(self, _name):
        return SafeGraphQuery(self)


@pytest.mark.asyncio
async def test_graph_lookup_does_not_interpolate_memory_ids_into_postgrest_or_filters(monkeypatch):
    database = SafeGraphDatabase()
    monkeypatch.setattr(memory_graph, "get_db", lambda: database)
    hostile_id = "m-1,or=(user_id.neq.owner)"

    result = await memory_graph.get_connected_memories(
        "owner", hostile_id, depth=2, relation_types=["related_to"]
    )

    assert result == []
    assert len(database.calls) == 2
    assert all(("user_id", "owner") in call for call in database.calls)
    assert ("source_id", hostile_id[:256]) in database.calls[0]
    assert ("target_id", hostile_id[:256]) in database.calls[1]
