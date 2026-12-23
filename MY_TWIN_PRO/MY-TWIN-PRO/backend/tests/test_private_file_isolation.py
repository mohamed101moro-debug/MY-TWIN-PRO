"""Owner-isolation regression tests for the private file storage service."""
from types import SimpleNamespace

import pytest

from app.infrastructure.storage.file_storage import FileStorage, FileStorageError


class FakeQuery:
    def __init__(self, db):
        self.db = db
        self.filters = {}
        self.start = 0
        self.stop = None
        self.operation = "select"

    def select(self, *_args, **_kwargs):
        self.operation = "select"
        return self

    def eq(self, key, value):
        self.filters[key] = value
        return self

    def order(self, *_args, **_kwargs):
        return self

    def range(self, start, end):
        self.start, self.stop = start, end + 1
        return self

    def limit(self, count):
        self.stop = count
        return self

    def delete(self):
        self.operation = "delete"
        return self

    def execute(self):
        matched = [
            row for row in self.db.rows
            if all(row.get(key) == value for key, value in self.filters.items())
        ]
        if self.operation == "delete":
            self.db.rows = [row for row in self.db.rows if row not in matched]
            return SimpleNamespace(data=matched)
        if self.stop is not None:
            matched = matched[self.start:self.stop]
        return SimpleNamespace(data=matched)


class FakeBucket:
    def __init__(self):
        self.signed_paths = []
        self.removed_paths = []

    def create_signed_url(self, path, _ttl):
        self.signed_paths.append(path)
        return SimpleNamespace(data={
            "signedURL": (
                "https://storage.test/storage/v1/object/sign/"
                f"mytwin-private-files/{path}?token=test"
            )
        })

    def remove(self, paths):
        self.removed_paths.extend(paths)
        return SimpleNamespace(data=[])


class FakeStorage:
    def __init__(self):
        self.bucket = FakeBucket()

    def from_(self, _bucket):
        return self.bucket


class FakeDB:
    def __init__(self):
        self.rows = [
            {
                "id": "file-a", "user_id": "user-a",
                "object_path": "user-a/file-a.pdf", "file_name": "a.pdf",
                "mime_type": "application/pdf", "size_bytes": 100,
                "sha256": "a" * 64, "created_at": "2026-12-01T00:00:00Z",
                "bucket_id": "mytwin-private-files",
            },
            {
                "id": "file-b", "user_id": "user-b",
                "object_path": "user-b/file-b.pdf", "file_name": "b.pdf",
                "mime_type": "application/pdf", "size_bytes": 100,
                "sha256": "b" * 64, "created_at": "2026-12-01T00:00:00Z",
                "bucket_id": "mytwin-private-files",
            },
        ]
        self.storage = FakeStorage()

    def table(self, _name):
        return FakeQuery(self)


@pytest.fixture
def isolated_file_storage(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://storage.test")
    db = FakeDB()
    monkeypatch.setattr(FileStorage, "_db", lambda _self: db)
    return FileStorage(), db


def test_file_listing_never_returns_another_users_records(isolated_file_storage):
    service, _db = isolated_file_storage

    records = service.list_for_user("user-a")

    assert [record["id"] for record in records] == ["file-a"]
    assert all("user_id" not in record for record in records)


def test_signed_download_rejects_another_users_file(isolated_file_storage):
    service, db = isolated_file_storage

    with pytest.raises(FileStorageError) as error:
        service.signed_download_url("user-a", "file-b")

    assert error.value.code == "file_not_found"
    assert error.value.status_code == 404
    assert db.storage.bucket.signed_paths == []


def test_signed_download_uses_only_the_owned_object_path(isolated_file_storage):
    service, db = isolated_file_storage

    result = service.signed_download_url("user-a", "file-a")

    assert result["id"] == "file-a"
    assert result["expires_in"] == 300
    assert db.storage.bucket.signed_paths == ["user-a/file-a.pdf"]


def test_delete_rejects_another_users_file_without_touching_storage(isolated_file_storage):
    service, db = isolated_file_storage

    with pytest.raises(FileStorageError) as error:
        service.delete("user-a", "file-b")

    assert error.value.code == "file_not_found"
    assert db.storage.bucket.removed_paths == []
    assert {row["id"] for row in db.rows} == {"file-a", "file-b"}


def test_delete_removes_only_the_owned_object_and_metadata(isolated_file_storage):
    service, db = isolated_file_storage

    assert service.delete("user-a", "file-a") is True

    assert db.storage.bucket.removed_paths == ["user-a/file-a.pdf"]
    assert [row["id"] for row in db.rows] == ["file-b"]
