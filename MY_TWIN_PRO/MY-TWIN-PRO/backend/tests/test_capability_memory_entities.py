"""TCMA structured capability entities share the canonical memory store."""
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.memory import unified_memory


class Query:
    def __init__(self, db, table):
        self.db = db
        self.table_name = table
        self.filters = {}
        self.operation = "select"
        self.payload = None
        self.max_rows = None
        self.order_desc = False

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.filters[key] = value
        return self

    def order(self, _key, desc=False):
        self.order_desc = desc
        return self

    def limit(self, value):
        self.max_rows = value
        return self

    def insert(self, payload):
        self.operation = "insert"
        self.payload = dict(payload)
        return self

    def execute(self):
        rows = self.db.tables.setdefault(self.table_name, [])
        if self.operation == "insert":
            row = {"id": str(uuid4()), **self.payload}
            rows.append(row)
            return SimpleNamespace(data=[dict(row)])
        matched = [
            row for row in rows
            if all(row.get(key) == value for key, value in self.filters.items())
        ]
        if self.order_desc:
            matched.sort(key=lambda row: row.get("created_at", ""), reverse=True)
        if self.max_rows is not None:
            matched = matched[:self.max_rows]
        return SimpleNamespace(data=[dict(row) for row in matched], count=len(matched))


class Database:
    def __init__(self, user_ids):
        self.tables = {
            "profiles": [
                {"id": user_id, "status": "active", "deleted_at": None}
                for user_id in user_ids
            ],
            "emotional_memory": [],
        }

    def table(self, name):
        return Query(self, name)


@pytest.fixture
def tcma(monkeypatch):
    user_a, user_b = str(uuid4()), str(uuid4())
    db = Database([user_a, user_b])
    monkeypatch.setattr(unified_memory, "DB_AVAILABLE", True)
    monkeypatch.setattr(unified_memory, "get_db", lambda: db)
    return unified_memory.UnifiedMemoryEngine(), db, user_a, user_b


@pytest.mark.asyncio
async def test_capability_entity_store_read_and_append_uses_canonical_tcma(tcma):
    memory, db, owner_id, _other_id = tcma
    entity_id = f"{owner_id}_project-001"

    await memory.store_entity("code_project", entity_id, {
        "user_id": owner_id, "idea": "Private project", "decisions": [],
    })
    initial = await memory.get_entity("code_project", entity_id, user_id=owner_id)
    assert initial["idea"] == "Private project"

    await memory.append_to_entity(
        "code_project", entity_id, "decisions", {"decision": "use FastAPI"}
    )
    current = await memory.get_entity("code_project", entity_id, user_id=owner_id)
    assert current["decisions"] == [{"decision": "use FastAPI"}]

    rows = db.tables["emotional_memory"]
    assert len(rows) == 2
    assert all(row["arabic_category"] == "__TCMA_ENTITY__:code_project" for row in rows)
    assert all(row["user_id"] == owner_id for row in rows)
    assert all(json.loads(row["cultural_context"])["user_id"] == owner_id for row in rows)


@pytest.mark.asyncio
async def test_entity_reads_and_lists_cannot_cross_user_boundaries(tcma):
    memory, _db, user_a, user_b = tcma
    key_a = f"{user_a}_project"
    key_b = f"{user_b}_project"
    await memory.store_entity("code_project", key_a, {"user_id": user_a, "name": "A"})
    await memory.store_entity("code_project", key_b, {"user_id": user_b, "name": "B"})

    assert (await memory.get_entity("code_project", key_a))["name"] == "A"
    assert [item["name"] for item in await memory.get_entity_list("code_project", user_a)] == ["A"]
    with pytest.raises(PermissionError, match="entity_owner_mismatch"):
        await memory.get_entity("code_project", key_b, user_id=user_a)
    with pytest.raises(PermissionError, match="entity_owner_mismatch"):
        await memory.store_entity("code_project", key_b, {"user_id": user_a, "name": "spoof"})


@pytest.mark.asyncio
async def test_structured_entities_are_not_returned_as_chat_memories(tcma):
    memory, db, owner_id, _other_id = tcma
    await memory.store_entity("visual_prefs", owner_id, {
        "user_id": owner_id, "preferred_style": "cinematic",
    })
    db.tables["emotional_memory"].append({
        "id": "conversation-1",
        "user_id": owner_id,
        "expressed_text": "I prefer concise answers",
        "real_emotion": "neutral",
        "importance": 80,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "arabic_category": "conversation",
    })

    result = await memory.retrieve(owner_id, "preferences", limit=20)
    assert result["count"] == 1
    assert result["memories"][0]["content"] == "I prefer concise answers"


@pytest.mark.asyncio
async def test_entity_write_rejects_missing_or_inactive_owner(tcma):
    memory, db, owner_id, _other_id = tcma
    with pytest.raises(ValueError, match="entity_owner_missing"):
        await memory.store_entity("code_project", "not-an-owner-key", {"idea": "x"})

    db.tables["profiles"] = []
    with pytest.raises(PermissionError, match="entity_owner_not_active"):
        await memory.store_entity("visual_prefs", owner_id, {"preferred_style": "noir"})


@pytest.mark.asyncio
async def test_uuid_entity_key_can_be_scoped_by_explicit_owner(tcma):
    memory, _db, owner_id, _other_id = tcma
    dream_id = str(uuid4())
    await memory.store_entity("dream_emotions", dream_id, {
        "user_id": owner_id,
        "emotion": "curiosity",
    })

    result = await memory.get_entity(
        "dream_emotions", dream_id, user_id=owner_id
    )
    assert result["emotion"] == "curiosity"
    assert result["user_id"] == owner_id
