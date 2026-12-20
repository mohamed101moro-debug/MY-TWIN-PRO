"""HTTP-level owner-isolation tests with cryptographically signed Supabase-style JWTs.

The test uses the real FastAPI auth dependency and project router. Only the
database transport is isolated; JWT signature, audience, expiry, Authorization
header handling, active-profile enforcement and HTTP route execution are real.
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import auth as auth_dependency
from app.api.routes.projects import router as projects_router
from app.core import security


class Query:
    def __init__(self, db, table):
        self.db = db
        self.table_name = table
        self.filters = []
        self.operation = "select"
        self.payload = None
        self.limit_count = None

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, count):
        self.limit_count = count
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
        rows = self.db.tables.setdefault(self.table_name, [])
        if self.operation == "insert":
            row = {"id": str(uuid4()), **self.payload}
            rows.append(row)
            return type("Result", (), {"data": [dict(row)]})()

        matched = [
            row for row in rows
            if all(row.get(key) == value for key, value in self.filters)
        ]
        if self.limit_count is not None:
            matched = matched[:self.limit_count]

        if self.operation == "update":
            for row in matched:
                row.update(self.payload)
            result = [dict(row) for row in matched]
        elif self.operation == "delete":
            for row in matched:
                rows.remove(row)
            result = []
        else:
            result = [dict(row) for row in matched]
        return type("Result", (), {"data": result})()


class IsolatedDatabase:
    def __init__(self, user_ids):
        self.tables = {
            "profiles": [
                {"id": user_id, "status": "active", "deleted_at": None}
                for user_id in user_ids
            ],
            "projects": [],
        }

    def table(self, name):
        return Query(self, name)


@pytest.fixture
def authenticated_project_api(monkeypatch):
    secret = "isolated-ci-only-jwt-signing-secret-not-production"
    user_a, user_b = str(uuid4()), str(uuid4())
    db = IsolatedDatabase([user_a, user_b])
    monkeypatch.setattr(security, "SUPABASE_JWT_SECRET", secret)
    monkeypatch.setattr(auth_dependency, "SECURITY_AVAILABLE", True)

    from app.infrastructure.database import supabase_client
    monkeypatch.setattr(supabase_client, "get_db", lambda: db)

    app = FastAPI()
    app.include_router(projects_router)
    client = TestClient(app)

    def bearer(user_id, *, expiry=3600):
        payload = {
            "sub": user_id,
            "aud": "authenticated",
            "role": "authenticated",
            "exp": datetime.now(timezone.utc) + timedelta(seconds=expiry),
        }
        return {"Authorization": f"Bearer {jwt.encode(payload, secret, algorithm='HS256')}"}

    return client, bearer, user_a, user_b, db


def test_signed_in_owner_can_complete_project_crud(authenticated_project_api):
    client, bearer, owner_id, _other_id, db = authenticated_project_api
    headers = bearer(owner_id)

    created = client.post(
        "/api/projects",
        headers=headers,
        json={
            "type": "study",
            "title": "Authenticated project",
            "preview": "created through HTTP",
            "data": {"stage": 1},
            "tags": ["phase-two"],
            "pinned": False,
            "user_id": "attacker-controlled-id",
        },
    )
    assert created.status_code == 201
    project = created.json()["project"]
    project_id = project["id"]
    assert project["user_id"] == owner_id
    assert project["user_id"] != "attacker-controlled-id"

    listed = client.get("/api/projects", headers=headers)
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()["projects"]] == [project_id]

    updated = client.put(
        f"/api/projects/{project_id}",
        headers=headers,
        json={"title": "Updated by owner", "data": {"stage": 2}},
    )
    assert updated.status_code == 200
    assert updated.json()["project"]["title"] == "Updated by owner"

    deleted = client.delete(f"/api/projects/{project_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["status"] == "deleted"
    assert not db.tables["projects"]


def test_signed_in_user_cannot_read_update_or_delete_another_users_project(authenticated_project_api):
    client, bearer, owner_id, other_id, _db = authenticated_project_api
    created = client.post(
        "/api/projects",
        headers=bearer(owner_id),
        json={"type": "work", "title": "Private owner data"},
    )
    project_id = created.json()["project"]["id"]
    foreign_headers = bearer(other_id)

    assert client.get(f"/api/projects/{project_id}", headers=foreign_headers).status_code == 404
    assert client.put(
        f"/api/projects/{project_id}", headers=foreign_headers, json={"title": "Hijacked"}
    ).status_code == 404
    assert client.delete(f"/api/projects/{project_id}", headers=foreign_headers).status_code == 404

    still_owned = client.get(f"/api/projects/{project_id}", headers=bearer(owner_id))
    assert still_owned.status_code == 200
    assert still_owned.json()["project"]["title"] == "Private owner data"


def test_missing_invalid_and_expired_bearer_tokens_are_rejected(authenticated_project_api):
    client, bearer, owner_id, _other_id, _db = authenticated_project_api
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/projects", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401
    assert client.get("/api/projects", headers=bearer(owner_id, expiry=-60)).status_code == 401
