from pathlib import Path

import pytest

from app.infrastructure.storage.file_storage import (
    BUCKET,
    FileStorageError,
    MAX_FILE_SIZE_BYTES,
    detect_and_validate_content,
    sanitize_filename,
)


def test_filename_is_reduced_to_safe_display_basename():
    assert sanitize_filename("../../private\\avatar.png") == "avatar.png"


def test_rejects_unknown_extensions():
    with pytest.raises(FileStorageError) as error:
        detect_and_validate_content("payload.exe", b"MZ...")
    assert error.value.code == "unsupported_file_type"


def test_rejects_mime_spoofing_and_content_mismatch():
    with pytest.raises(FileStorageError) as error:
        detect_and_validate_content("avatar.png", b"not a png", "image/png")
    assert error.value.code == "file_content_mismatch"


def test_accepts_valid_png_signature_and_rejects_claimed_mime_mismatch():
    png = bytes.fromhex("89504e470d0a1a0a") + b"payload"
    assert detect_and_validate_content("avatar.png", png, "image/png") == "image/png"
    with pytest.raises(FileStorageError) as error:
        detect_and_validate_content("avatar.png", png, "image/jpeg")
    assert error.value.code == "declared_content_type_mismatch"


def test_rejects_files_above_storage_limit():
    with pytest.raises(FileStorageError) as error:
        detect_and_validate_content("notes.txt", b"a" * (MAX_FILE_SIZE_BYTES + 1))
    assert error.value.code == "file_too_large"


def test_migration_defines_private_bucket_owner_scope_and_metadata_only():
    migration = (
        Path(__file__).resolve().parents[2]
        / "supabase/migrations/20261219021821_private_user_file_storage.sql"
    ).read_text(encoding="utf-8")
    assert "'mytwin-private-files'" in migration
    assert "public = false" in migration
    assert "enable row level security" in migration.lower()
    assert "split_part(object_path, '/', 1) = user_id::text" in migration
    assert "revoke all on public.user_files from anon, authenticated" in migration
    assert "bytea" not in migration.lower()


def test_file_download_and_delete_resolve_metadata_by_owner_before_storage(monkeypatch):
    from types import SimpleNamespace
    from app.infrastructure.storage.file_storage import FileStorage

    filters = []
    storage_calls = []

    class Query:
        def select(self, *_args, **_kwargs):
            return self

        def eq(self, key, value):
            filters.append((key, value))
            return self

        def limit(self, _value):
            return self

        def execute(self):
            return SimpleNamespace(data=[])

    class Storage:
        def from_(self, bucket):
            storage_calls.append(bucket)
            raise AssertionError("storage must not be touched for a non-owner")

    class Database:
        storage = Storage()

        def table(self, name):
            assert name == "user_files"
            return Query()

    monkeypatch.setattr(FileStorage, "_db", staticmethod(lambda: Database()))
    service = FileStorage()

    with pytest.raises(FileStorageError) as download_error:
        service.signed_download_url("owner-a", "file-owned-by-b")
    assert download_error.value.status_code == 404

    with pytest.raises(FileStorageError) as delete_error:
        service.delete("owner-a", "file-owned-by-b")
    assert delete_error.value.status_code == 404

    assert filters.count(("id", "file-owned-by-b")) == 2
    assert filters.count(("user_id", "owner-a")) == 2
    assert storage_calls == []



def test_rejects_storage_object_path_outside_owner_namespace(monkeypatch):
    from types import SimpleNamespace
    from app.infrastructure.storage.file_storage import FileStorage

    storage_calls = []

    class Query:
        def select(self, *_args, **_kwargs):
            return self

        def eq(self, *_args, **_kwargs):
            return self

        def limit(self, _value):
            return self

        def execute(self):
            return SimpleNamespace(data=[{
                "id": "file-1",
                "user_id": "owner-a",
                "bucket_id": BUCKET,
                "object_path": "owner-b/secret.png",
            }])

    class Storage:
        def from_(self, bucket):
            storage_calls.append(bucket)
            raise AssertionError("storage must not be accessed for an out-of-scope path")

    class Database:
        storage = Storage()

        def table(self, name):
            assert name == "user_files"
            return Query()

    monkeypatch.setattr(FileStorage, "_db", staticmethod(lambda: Database()))
    with pytest.raises(FileStorageError) as error:
        FileStorage().signed_download_url("owner-a", "file-1")
    assert error.value.status_code == 403
    assert error.value.code == "file_storage_scope_violation"
    assert storage_calls == []


def test_signed_download_url_ttl_is_bounded():
    from app.infrastructure.storage.file_storage import FileStorage

    with pytest.raises(FileStorageError) as error:
        FileStorage().signed_download_url("owner-a", "file-1", expires_in=86400)
    assert error.value.code == "invalid_signed_url_ttl"


def test_signed_url_extraction_supports_nested_storage_sdk_response(monkeypatch):
    from types import SimpleNamespace
    from app.infrastructure.storage.file_storage import FileStorage

    monkeypatch.setenv("MYTWIN_TEST_SUPABASE_URL", "http://127.0.0.1:54321")
    response = SimpleNamespace(data={"data": {
        "signedURL": "/object/sign/mytwin-private-files/owner-a/file.pdf?token=local-test"
    }})
    candidate = FileStorage._extract_signed_url(response)
    assert candidate == "/object/sign/mytwin-private-files/owner-a/file.pdf?token=local-test"
    assert FileStorage._resolve_signed_url(candidate) == (
        "http://127.0.0.1:54321/storage/v1/object/sign/"
        "mytwin-private-files/owner-a/file.pdf?token=local-test"
    )


def test_signed_url_extraction_supports_snake_case_and_checks_origin(monkeypatch):
    from app.infrastructure.storage.file_storage import FileStorage

    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    candidate = FileStorage._extract_signed_url({
        "data": {"signed_url": "https://project.supabase.co/storage/v1/object/sign/"
                               "mytwin-private-files/owner-a/file.pdf?token=local-test"}
    })
    assert candidate is not None
    assert FileStorage._resolve_signed_url(candidate) == candidate

    with pytest.raises(RuntimeError, match="signed_url_origin_mismatch"):
        FileStorage._resolve_signed_url(
            "https://attacker.example/storage/v1/object/sign/"
            "mytwin-private-files/owner-a/file.pdf?token=bad"
        )


def test_signed_url_rejects_unexpected_storage_path(monkeypatch):
    from app.infrastructure.storage.file_storage import FileStorage

    monkeypatch.setenv("MYTWIN_TEST_SUPABASE_URL", "http://127.0.0.1:54321")
    with pytest.raises(RuntimeError, match="signed_url_path_invalid"):
        FileStorage._resolve_signed_url("/object/sign/another-bucket/owner-a/file.pdf?token=x")
