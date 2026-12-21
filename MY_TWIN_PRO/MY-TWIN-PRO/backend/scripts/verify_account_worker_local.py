"""Disposable-local-Supabase integration test for account export, restore and purge.

This script refuses non-local Supabase URLs. It creates one synthetic Auth user,
profile and private PDF, exercises export and restore, then runs the real one-shot
cleanup worker against that disposable account and verifies Auth, profile,
metadata and Storage are all removed.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from supabase import create_client

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.routes import account
from app.infrastructure.storage.file_storage import BUCKET, FileStorageError

URL = os.environ.get("MYTWIN_TEST_SUPABASE_URL", "")
KEY = os.environ.get("MYTWIN_TEST_SUPABASE_SERVICE_KEY", "")


def require_local_target() -> None:
    if not URL or not KEY:
        raise RuntimeError("local_supabase_test_credentials_missing")
    if not (URL.startswith("http://127.0.0.1:") or URL.startswith("http://localhost:")):
        raise RuntimeError("refusing_non_local_supabase_target")


def ensure_private_bucket(db) -> None:
    """Create the app's private bucket in the disposable local stack when absent."""
    buckets = db.storage.list_buckets()
    bucket_items = getattr(buckets, "data", buckets)
    existing = set()
    for item in bucket_items or []:
        if isinstance(item, dict):
            bucket_id = item.get("id") or item.get("name")
        else:
            bucket_id = getattr(item, "id", None) or getattr(item, "name", None)
        if bucket_id:
            existing.add(bucket_id)
    if BUCKET not in existing:
        db.storage.create_bucket(BUCKET, options={"public": False})


def response_rows(response) -> list[dict]:
    data = getattr(response, "data", None)
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return [data]
    return []


def main() -> None:
    require_local_target()
    db = create_client(URL, KEY)
    email = f"mytwin-worker-{uuid.uuid4().hex}@example.test"
    password = f"LocalOnly-{uuid.uuid4().hex}-A9!"
    user_id = None
    other_user_id = None
    object_path = None
    other_object_path = None
    other_file_id = str(uuid.uuid4())

    try:
        created = db.auth.admin.create_user({
            "email": email,
            "password": password,
            "email_confirm": True,
        })
        user = getattr(created, "user", None)
        user_id = getattr(user, "id", None)
        if not user_id:
            raise RuntimeError("local_test_auth_user_creation_not_confirmed")

        ensure_private_bucket(db)

        profile = {
            "id": user_id,
            "email": email,
            "status": "pending_deletion",
            "deleted_at": (datetime.now(timezone.utc) - timedelta(days=31)).isoformat(),
            "deletion_started_at": None,
            "push_token": "must-not-appear-in-export",
        }
        db.table("profiles").upsert(profile, on_conflict="id").execute()

        content = b"%PDF-1.4\n% MyTwin disposable worker integration test\n%%EOF\n"
        file_id = str(uuid.uuid4())
        object_path = f"{user_id}/{file_id}.pdf"
        db.storage.from_(BUCKET).upload(
            object_path,
            content,
            file_options={"content-type": "application/pdf", "upsert": "false"},
        )
        db.table("user_files").insert({
            "id": file_id,
            "user_id": user_id,
            "bucket_id": BUCKET,
            "object_path": object_path,
            "file_name": "worker-test.pdf",
            "mime_type": "application/pdf",
            "size_bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }).execute()

        # A second active owner proves that export, signed URLs, deletion and
        # the cleanup worker cannot cross account boundaries.
        other_email = f"mytwin-owner-b-{uuid.uuid4().hex}@example.test"
        other_created = db.auth.admin.create_user({
            "email": other_email,
            "password": f"LocalOnly-{uuid.uuid4().hex}-B8!",
            "email_confirm": True,
        })
        other_user = getattr(other_created, "user", None)
        other_user_id = getattr(other_user, "id", None)
        if not other_user_id:
            raise RuntimeError("local_test_second_auth_user_creation_not_confirmed")
        db.table("profiles").upsert({
            "id": other_user_id,
            "email": other_email,
            "status": "active",
        }, on_conflict="id").execute()
        other_object_path = f"{other_user_id}/{other_file_id}.pdf"
        db.storage.from_(BUCKET).upload(
            other_object_path,
            content,
            file_options={"content-type": "application/pdf", "upsert": "false"},
        )
        db.table("user_files").insert({
            "id": other_file_id,
            "user_id": other_user_id,
            "bucket_id": BUCKET,
            "object_path": other_object_path,
            "file_name": "owner-b-private.pdf",
            "mime_type": "application/pdf",
            "size_bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }).execute()

        account.get_db = lambda: db
        account.file_storage._db = lambda: db

        exported = asyncio.run(account.export_all_data(user_id))
        assert exported["data"]["profile"]["id"] == user_id
        assert "push_token" not in exported["data"]["profile"]
        assert len(exported["data"]["files"]) == 1
        assert exported["data"]["files"][0]["download_url"]
        assert exported["data"]["files"][0]["download_url_expires_at"]
        assert all(row["id"] != other_file_id for row in exported["data"]["files"])

        try:
            account.file_storage.signed_download_url(user_id, other_file_id)
        except FileStorageError as exc:
            assert exc.code == "file_not_found"
        else:
            raise AssertionError("owner A received a signed URL for owner B's file")

        try:
            account.file_storage.delete(user_id, other_file_id)
        except FileStorageError as exc:
            assert exc.code == "file_not_found"
        else:
            raise AssertionError("owner A deleted owner B's file")

        restored = asyncio.run(account.restore_account(user_id))
        assert restored["status"] == "active"
        active = db.table("profiles").select("status,deleted_at,deletion_started_at").eq("id", user_id).single().execute().data
        assert active["status"] == "active"
        assert active["deleted_at"] is None
        assert active["deletion_started_at"] is None

        db.table("profiles").update({
            "status": "pending_deletion",
            "deleted_at": (datetime.now(timezone.utc) - timedelta(days=31)).isoformat(),
            "deletion_started_at": None,
        }).eq("id", user_id).execute()

        deleted_count = asyncio.run(account.run_deletion_cleanup())
        assert deleted_count == 1, f"expected one deleted account, got {deleted_count}"
        assert not response_rows(db.table("profiles").select("id").eq("id", user_id).execute())
        assert not response_rows(db.table("user_files").select("id").eq("user_id", user_id).execute())

        try:
            db.auth.admin.get_user_by_id(user_id)
        except Exception as exc:
            status = getattr(exc, "status", None) or getattr(exc, "status_code", None)
            if status != 404 and "not found" not in str(exc).lower():
                raise
        else:
            raise AssertionError("Auth user still exists after cleanup")

        remaining_objects = db.storage.from_(BUCKET).list(user_id)
        assert not remaining_objects, f"storage objects remain: {len(remaining_objects)}"
        assert db.table("profiles").select("id").eq("id", other_user_id).single().execute().data["id"] == other_user_id
        assert db.table("user_files").select("id").eq("id", other_file_id).eq("user_id", other_user_id).single().execute().data["id"] == other_file_id
        assert len(db.storage.from_(BUCKET).list(other_user_id)) == 1
        print("PASS: export, restore, owner isolation, cross-owner URL/delete denial, and scoped purge")
    finally:
        if other_user_id:
            try:
                if other_object_path:
                    db.storage.from_(BUCKET).remove([other_object_path])
            except Exception:
                pass
            try:
                db.table("user_files").delete().eq("user_id", other_user_id).execute()
            except Exception:
                pass
            try:
                db.table("profiles").delete().eq("id", other_user_id).execute()
            except Exception:
                pass
            try:
                db.auth.admin.delete_user(other_user_id)
            except Exception:
                pass
        if user_id:
            try:
                if object_path:
                    db.storage.from_(BUCKET).remove([object_path])
            except Exception:
                pass
            try:
                db.table("user_files").delete().eq("user_id", user_id).execute()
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
