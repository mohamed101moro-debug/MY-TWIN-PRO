"""Full owner-isolation contract tests for the projects CRUD API."""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.routes import projects


class MemoryQuery:
    def __init__(self, db):
        self.db = db
        self.filters = []
        self.operation = "select"
        self.payload = None
        self.limit_value = None

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, value):
        self.limit_value = value
        return self

    def insert(self, payload):
        self.operation, self.payload = "insert", dict(payload)
        return self

    def update(self, payload):
        self.operation, self.payload = "update", dict(payload)
        return self

    def delete(self):
        self.operation = "delete"
        return self

    def execute(self):
        if self.operation == "insert":
            row = {"id": "project-created", **self.payload}
            self.db.rows[row["id"]] = row
            return SimpleNamespace(data=[dict(row)])

        matches = [
            row for row in self.db.rows.values()
            if all(row.get(key) == value for key, value in self.filters)
        ]
        if self.limit_value is not None:
            matches = matches[:self.limit_value]

        if self.operation == "update":
            updated = []
            for row in matches:
                row.update(self.payload)
                updated.append(dict(row))
            return SimpleNamespace(data=updated)

        if self.operation == "delete":
            for row in matches:
                self.db.rows.pop(row["id"], None)
            return SimpleNamespace(data=[])

        return SimpleNamespace(data=[dict(row) for row in matches])


class MemoryDatabase:
    def __init__(self, rows=None):
        self.rows = {row["id"]: dict(row) for row in (rows or [])}

    def table(self, _name):
        return MemoryQuery(self)


@pytest.fixture
def memory_db(monkeypatch):
    from app.infrastructure.database import supabase_client

    db = MemoryDatabase([
        {"id": "a-project", "user_id": "owner-a", "title": "A", "type": "study", "data": {}},
        {"id": "b-project", "user_id": "owner-b", "title": "B", "type": "study", "data": {}},
    ])
    monkeypatch.setattr(supabase_client, "get_db", lambda: db)
    return db


@pytest.mark.asyncio
async def test_project_list_returns_only_authenticated_owners_rows(memory_db):
    result = await projects.get_projects(user_id="owner-a", project_type=None, limit=50)
    assert [row["id"] for row in result["projects"]] == ["a-project"]


@pytest.mark.asyncio
async def test_project_create_assigns_authenticated_owner(memory_db):
    request = projects.ProjectCreate(type="tool", title="Created", data={})
    result = await projects.create_project(request, user_id="owner-a")
    assert result["project"]["user_id"] == "owner-a"
    assert memory_db.rows["project-created"]["user_id"] == "owner-a"


@pytest.mark.asyncio
async def test_project_update_is_owner_scoped(memory_db):
    request = projects.ProjectUpdate(title="Updated A")
    result = await projects.update_project("a-project", request, user_id="owner-a")
    assert result["project"]["title"] == "Updated A"
    assert memory_db.rows["b-project"]["title"] == "B"


@pytest.mark.asyncio
async def test_project_update_cannot_modify_another_owners_row(memory_db):
    request = projects.ProjectUpdate(title="Hijacked")
    with pytest.raises(HTTPException) as error:
        await projects.update_project("b-project", request, user_id="owner-a")
    assert error.value.status_code == 404
    assert memory_db.rows["b-project"]["title"] == "B"


@pytest.mark.asyncio
async def test_project_delete_is_owner_scoped(memory_db):
    result = await projects.delete_project("a-project", user_id="owner-a")
    assert result == {"status": "deleted", "id": "a-project"}
    assert "a-project" not in memory_db.rows
    assert "b-project" in memory_db.rows


@pytest.mark.asyncio
async def test_project_delete_cannot_remove_another_owners_row(memory_db):
    with pytest.raises(HTTPException) as error:
        await projects.delete_project("b-project", user_id="owner-a")
    assert error.value.status_code == 404
    assert "b-project" in memory_db.rows


@pytest.mark.asyncio
async def test_project_stats_rejects_cross_owner_identifier(memory_db):
    with pytest.raises(HTTPException) as error:
        await projects.get_project_stats("owner-b", user_id="owner-a")
    assert error.value.status_code == 403
