from pathlib import Path

import pytest

from app.infrastructure.storage.file_storage import (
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
