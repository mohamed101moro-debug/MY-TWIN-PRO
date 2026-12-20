from uuid import uuid4
from types import SimpleNamespace

import pytest

from app.twin_state import identity_service


class Query:
    def __init__(self, db, table):
        self.db, self.table = db, table
        self.filters = {}
        self.payload = None
        self.operation = "select"
        self.single = False

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.filters[key] = value
        return self

    def limit(self, _value):
        return self

    def maybe_single(self):
        self.single = True
        return self

    def upsert(self, payload, on_conflict=None):
        self.operation = "upsert"
        self.payload = dict(payload)
        self.conflict_key = on_conflict
        return self

    def execute(self):
        rows = self.db.tables.setdefault(self.table, [])
        if self.operation == "upsert":
            key = self.conflict_key or "id"
            found = next((row for row in rows if row.get(key) == self.payload.get(key)), None)
            if found:
                found.update(self.payload)
                return SimpleNamespace(data=[dict(found)])
            rows.append(dict(self.payload))
            return SimpleNamespace(data=[dict(self.payload)])
        found = [row for row in rows if all(row.get(k) == v for k, v in self.filters.items())]
        if self.single:
            return SimpleNamespace(data=dict(found[0]) if found else None)
        return SimpleNamespace(data=[dict(row) for row in found])


class Database:
    def __init__(self, user_id):
        self.tables = {
            "profiles": [{
                "id": user_id, "twin_name": "MyTwin A",
                "twin_gender": "female", "twin_style": "supportive",
                "status": "active", "deleted_at": None,
            }],
            "twin_internal_states": [{
                "user_id": user_id,
                "personality_dna": {
                    "empathy": 0.9, "curiosity": 0.95, "humor": 0.2,
                    "initiative": 0.8, "reflection": 0.9, "logic": 0.7,
                    "creativity": 0.85, "calmness": 0.8,
                },
                "continuity_snapshot": {},
                "continuity_revision": 4,
                "maturity_level": "growing",
            }],
        }
        self.requested_tables = []

    def table(self, name):
        self.requested_tables.append(name)
        return Query(self, name)


@pytest.mark.asyncio
async def test_identity_reads_canonical_twin_state_and_profile(monkeypatch):
    user_id = str(uuid4())
    db = Database(user_id)
    monkeypatch.setattr(identity_service, "get_db", lambda: db)

    identity = await identity_service.get_identity(user_id, lang="ar")

    assert identity["twin_name"] == "MyTwin A"
    assert identity["identity_source"] == "twin_internal_states.personality_dna"
    assert identity["personality_dna"]["curiosity"] == 0.95
    assert "فضولي" in identity["traits"]
    assert identity["evolution_stage"] == 4
    assert "twin_states" not in db.requested_tables
    assert "identity_model" not in db.requested_tables


@pytest.mark.asyncio
async def test_identity_evolution_persists_to_twin_internal_state(monkeypatch):
    user_id = str(uuid4())
    db = Database(user_id)
    monkeypatch.setattr(identity_service, "get_db", lambda: db)

    await identity_service.evolve(user_id, "مبادر", "internal reflection")
    identity = await identity_service.get_identity(user_id)

    assert "مبادر" in identity["traits"]
    assert identity["evolution_stage"] == 5
    assert db.tables["twin_internal_states"][0]["continuity_snapshot"]["identity"]["interaction_count"] == 1


@pytest.mark.asyncio
async def test_identity_context_uses_canonical_identity_service(monkeypatch):
    user_id = str(uuid4())
    db = Database(user_id)
    monkeypatch.setattr(identity_service, "get_db", lambda: db)

    from app.twin_state import relationship_service
    async def relationship(_user_id):
        return {"bond_level": 71, "stage": "trusted_companion"}
    monkeypatch.setattr(relationship_service, "load", relationship)

    from app.twin_brain import identity_service as context_service
    context = await context_service.get_identity_context(user_id, "en")

    assert context["twin_name"] == "MyTwin A"
    assert context["bond_level"] == 71
    assert context["phase"] == "trusted_companion"
    assert context["identity_source"] == "twin_internal_states.continuity_snapshot.identity"


@pytest.mark.asyncio
async def test_personality_dna_reads_and_writes_canonical_twin_state(monkeypatch):
    user_id = str(uuid4())
    db = Database(user_id)
    monkeypatch.setattr(identity_service, "get_db", lambda: db)

    from app.twin_state import internal_state
    monkeypatch.setattr(internal_state, "get_db", lambda: db)
    await internal_state.twin_internal_state.update_personality_dna(
        user_id, {"curiosity": 0.99, "empathy": 0.2}
    )

    dna = await internal_state.twin_internal_state.get_personality_dna(user_id)
    assert dna["curiosity"] == 0.99
    assert dna["empathy"] == 0.2
    assert db.tables["twin_internal_states"][0]["personality_dna"]["curiosity"] == 0.99
    assert "personality_dna" not in db.tables  # no parallel TCMA engine-output store


@pytest.mark.asyncio
async def test_identity_fails_closed_when_canonical_profile_store_is_unavailable(monkeypatch):
    def unavailable():
        raise RuntimeError("database credentials or connection unavailable")
    monkeypatch.setattr(identity_service, "get_db", unavailable)

    with pytest.raises(RuntimeError, match="canonical_twin_identity_unavailable"):
        await identity_service.get_identity(str(uuid4()))
