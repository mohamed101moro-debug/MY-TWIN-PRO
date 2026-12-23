"""Local HTTP/JWT integration for account lifecycle and owner-scoped projects.

Runs only against the disposable Supabase stack started by CI.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from supabase import create_client

URL = os.environ.get("MYTWIN_TEST_SUPABASE_URL", "")
SERVICE_KEY = os.environ.get("MYTWIN_TEST_SUPABASE_SERVICE_KEY", "")
ANON_KEY = os.environ.get("MYTWIN_TEST_SUPABASE_ANON_KEY", "")
JWT_SECRET = os.environ.get("MYTWIN_TEST_SUPABASE_JWT_SECRET", "")

if not URL.startswith(("http://127.0.0.1", "http://localhost")):
    raise RuntimeError("Refusing HTTP/JWT E2E outside disposable local Supabase")
if not all((SERVICE_KEY, ANON_KEY, JWT_SECRET)):
    raise RuntimeError("Missing local Supabase service, anon, or JWT credentials")

os.environ["SUPABASE_URL"] = URL
os.environ["SUPABASE_SERVICE_KEY"] = SERVICE_KEY
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = SERVICE_KEY
os.environ["SUPABASE_JWT_SECRET"] = JWT_SECRET

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.api.routes import account, projects  # noqa: E402
from app.infrastructure.database import supabase_client  # noqa: E402
from app.infrastructure.storage.file_storage import file_storage  # noqa: E402


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def create_auth_user(db: Any, anon: Any, label: str, *, pending: bool = False) -> tuple[str, str, str]:
    suffix = uuid.uuid4().hex
    email = f"mytwin-{label}-{suffix}@example.test"
    password = f"T3st!{suffix}"
    created = db.auth.admin.create_user(
        {"email": email, "password": password, "email_confirm": True}
    )
    user = created.user
    user_id = str(user.id)
    profile = {
        "id": user_id,
        "email": email,
        "status": "pending_deletion" if pending else "active",
        "deleted_at": (
            datetime.now(timezone.utc) + timedelta(days=1)
        ).isoformat() if pending else None,
        "deletion_started_at": None,
        "push_token": f"synthetic-push-secret-{suffix}",
        "purchase_token": f"synthetic-purchase-secret-{suffix}",
    }
    db.table("profiles").upsert(profile, on_conflict="id").execute()
    auth = anon.auth.sign_in_with_password({"email": email, "password": password})
    require(auth.session is not None, f"Auth session was not created for {label}")
    return user_id, auth.session.access_token, suffix


def main() -> None:
    db = create_client(URL, SERVICE_KEY)
    anon = create_client(URL, ANON_KEY)

    # All route dependencies use the same disposable service-role client.
    supabase_client.get_db = lambda: db
    account.get_db = lambda: db
    projects.get_db = lambda: db
    file_storage._db = lambda: db
    account.file_storage._db = lambda: db

    app = FastAPI()
    app.include_router(account.router)
    app.include_router(projects.router)

    created_ids: list[str] = []
    try:
        user_a, token_a, suffix_a = create_auth_user(db, anon, "owner-a", pending=True)
        created_ids.append(user_a)
        user_b, token_b, _ = create_auth_user(db, anon, "owner-b")
        created_ids.append(user_b)

        headers_a = {"Authorization": f"Bearer {token_a}"}
        headers_b = {"Authorization": f"Bearer {token_b}"}

        with TestClient(app) as client:
            require(
                client.get("/api/projects").status_code == 401,
                "Anonymous project list was not rejected",
            )
            require(
                client.get(
                    "/api/projects",
                    headers={"Authorization": "Bearer invalid-token"},
                ).status_code == 401,
                "Invalid JWT was not rejected",
            )

            restored = client.post("/api/account/restore", headers=headers_a)

            # Verify Telegram linking atomically against two real disposable Auth users.
            telegram_code_a = secrets.token_urlsafe(24)
            telegram_hash_a = hashlib.sha256(telegram_code_a.encode("utf-8")).hexdigest()
            db.table("telegram_link_codes").insert({
                "user_id": user_a,
                "code_hash": telegram_hash_a,
                "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat(),
            }).execute()
            linked_a = db.rpc(
                "consume_telegram_link_code",
                {"p_code_hash": telegram_hash_a, "p_chat_id": "701234567"},
            ).execute().data
            require(str(linked_a) == user_a, "Telegram code did not link to its owning account")
            profile_a = db.table("profiles").select("telegram_chat_id").eq("id", user_a).single().execute().data
            require(profile_a["telegram_chat_id"] == "701234567", "Telegram chat id was not persisted")
            replay_a = db.rpc(
                "consume_telegram_link_code",
                {"p_code_hash": telegram_hash_a, "p_chat_id": "701234567"},
            ).execute().data
            require(replay_a is None, "Telegram link code was reusable")

            telegram_code_b = secrets.token_urlsafe(24)
            telegram_hash_b = hashlib.sha256(telegram_code_b.encode("utf-8")).hexdigest()
            db.table("telegram_link_codes").insert({
                "user_id": user_b,
                "code_hash": telegram_hash_b,
                "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat(),
            }).execute()
            cross_owner_link = db.rpc(
                "consume_telegram_link_code",
                {"p_code_hash": telegram_hash_b, "p_chat_id": "701234567"},
            ).execute().data
            require(cross_owner_link is None, "A second account claimed an already-linked Telegram chat")

            expired_code = secrets.token_urlsafe(24)
            expired_hash = hashlib.sha256(expired_code.encode("utf-8")).hexdigest()
            db.table("telegram_link_codes").insert({
                "user_id": user_b,
                "code_hash": expired_hash,
                "expires_at": (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(),
            }).execute()
            expired_result = db.rpc(
                "consume_telegram_link_code",
                {"p_code_hash": expired_hash, "p_chat_id": "701234568"},
            ).execute().data
            require(expired_result is None, "Expired Telegram link code was accepted")
            require(
                restored.status_code == 200,
                f"Account restore failed: {restored.status_code} {restored.text}",
            )

            empty_b = client.get("/api/projects", headers=headers_b)
            require(empty_b.status_code == 200, f"Owner B list failed: {empty_b.text}")
            require(
                empty_b.json().get("projects") == [],
                "New owner B did not start with an empty project list",
            )

            create_a = client.post(
                "/api/projects",
                headers=headers_a,
                json={
                    "type": "e2e",
                    "title": "Owner A project",
                    "description": "local JWT ownership test",
                    "data": {"owner": "A"},
                    "tags": ["ci"],
                    "pinned": False,
                    "user_id": user_b,
                },
            )
            require(
                create_a.status_code == 201,
                f"Owner A project create failed: {create_a.status_code} {create_a.text}",
            )
            project_a = create_a.json()["project"]
            project_a_id = str(project_a["id"])
            require(
                str(project_a["user_id"]) == user_a,
                "Project owner was spoofable through request body",
            )

            create_b = client.post(
                "/api/projects",
                headers=headers_b,
                json={
                    "type": "e2e",
                    "title": "Owner B project",
                    "description": "local JWT ownership test",
                    "data": {"owner": "B"},
                    "tags": ["ci"],
                    "pinned": False,
                    "user_id": user_a,
                },
            )
            require(
                create_b.status_code == 201,
                f"Owner B project create failed: {create_b.status_code} {create_b.text}",
            )
            project_b = create_b.json()["project"]
            project_b_id = str(project_b["id"])
            require(
                str(project_b["user_id"]) == user_b,
                "Owner B project owner was spoofable",
            )

            require(
                client.get(f"/api/projects/{project_a_id}", headers=headers_b).status_code == 404,
                "Owner B read Owner A project",
            )
            require(
                client.put(
                    f"/api/projects/{project_a_id}",
                    headers=headers_b,
                    json={"title": "intrusion"},
                ).status_code == 404,
                "Owner B updated Owner A project",
            )
            require(
                client.delete(f"/api/projects/{project_a_id}", headers=headers_b).status_code == 404,
                "Owner B deleted Owner A project",
            )
            require(
                client.get(f"/api/projects/{project_b_id}", headers=headers_a).status_code == 404,
                "Owner A read Owner B project",
            )

            own_read = client.get(f"/api/projects/{project_a_id}", headers=headers_a)
            require(own_read.status_code == 200, f"Owner A could not read own project: {own_read.text}")
            own_update = client.put(
                f"/api/projects/{project_a_id}",
                headers=headers_a,
                json={"title": "Owner A updated"},
            )
            require(
                own_update.status_code == 200,
                f"Owner A could not update own project: {own_update.text}",
            )

            export = client.get("/api/account/export", headers=headers_a)
            require(
                export.status_code == 200,
                f"Account export failed: {export.status_code} {export.text}",
            )
            export_payload = export.json()
            export_text = json.dumps(export_payload, sort_keys=True)
            require(
                f"synthetic-push-secret-{suffix_a}" not in export_text,
                "Push token leaked in account export",
            )
            require(
                f"synthetic-purchase-secret-{suffix_a}" not in export_text,
                "Purchase token leaked in account export",
            )
            exported_projects = export_payload.get("data", {}).get("projects", [])
            require(
                any(str(row.get("id")) == project_a_id for row in exported_projects),
                "Account export omitted the owner's project",
            )
            require(
                not any(str(row.get("id")) == project_b_id for row in exported_projects),
                "Account export leaked another owner's project",
            )

            deletion = client.delete("/api/account/delete", headers=headers_a)
            require(
                deletion.status_code == 200
                and deletion.json().get("status") == "pending_deletion",
                f"Account deletion scheduling failed: {deletion.status_code} {deletion.text}",
            )
            require(
                client.get("/api/projects", headers=headers_a).status_code == 403,
                "Pending-deletion account retained active API access",
            )

            restored_again = client.post("/api/account/restore", headers=headers_a)
            require(
                restored_again.status_code == 200,
                f"Restore after deletion scheduling failed: {restored_again.text}",
            )
            require(
                client.get(f"/api/projects/{project_a_id}", headers=headers_a).status_code == 200,
                "Restored owner could not access own project",
            )

        print(
            "PASS: real local JWT auth, account export/restore/delete scheduling, "
            "project CRUD, redaction, and two-owner HTTP isolation"
        )
    finally:
        for user_id in created_ids:
            try:
                db.table("telegram_link_codes").delete().eq("user_id", user_id).execute()
            except Exception:
                pass
            try:
                db.table("projects").delete().eq("user_id", user_id).execute()
            except Exception:
                pass
            try:
                db.table("profiles").delete().eq("id", user_id).execute()
            except Exception:
                pass
            try:
                db.auth.admin.delete_user(user_id)
            except Exception:
                pass


if __name__ == "__main__":
    main()
