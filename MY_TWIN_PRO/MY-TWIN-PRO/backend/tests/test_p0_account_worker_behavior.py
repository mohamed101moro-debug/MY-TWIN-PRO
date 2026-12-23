from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.api.routes import account


class Query:
    def __init__(self, data=None):
        self.data = data
        self.filters = []
        self.update_payload = None
        self.deleted = False

    def update(self, payload):
        self.update_payload = payload
        return self

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, *args):
        self.filters.append(("eq", *args))
        return self

    def lte(self, *args):
        self.filters.append(("lte", *args))
        return self

    def is_(self, *args):
        self.filters.append(("is", *args))
        return self

    def execute(self):
        return SimpleNamespace(data=self.data)


class ProfilesDB:
    def __init__(self, data):
        self.query = Query(data)

    def table(self, name):
        assert name == "profiles"
        return self.query


def test_claim_account_uses_compare_and_swap_and_accepts_expired_lease(monkeypatch):
    monkeypatch.setattr(account, "_utc_now", lambda: account.datetime(2026, 12, 21, tzinfo=account.timezone.utc))
    db = ProfilesDB([{"id": "user-a"}])
    old_lease = account._iso(account._utc_now() - timedelta(minutes=account.LEASE_MINUTES + 1))

    claimed = account._claim_account(
        db,
        {"id": "user-a", "deletion_started_at": old_lease},
        account._iso(account._utc_now()),
    )

    assert claimed == account._iso(account._utc_now())
    assert ("eq", "deletion_started_at", old_lease) in db.query.filters
    assert ("eq", "status", "pending_deletion") in db.query.filters


def test_claim_account_skips_a_live_lease(monkeypatch):
    now = account.datetime(2026, 12, 21, tzinfo=account.timezone.utc)
    monkeypatch.setattr(account, "_utc_now", lambda: now)
    db = ProfilesDB([{"id": "user-a"}])

    claimed = account._claim_account(
        db,
        {"id": "user-a", "deletion_started_at": account._iso(now - timedelta(minutes=5))},
        account._iso(now),
    )

    assert claimed is None
    assert db.query.update_payload is None


def test_renew_lease_requires_the_previous_lease_value(monkeypatch):
    now = account.datetime(2026, 12, 21, 1, tzinfo=account.timezone.utc)
    monkeypatch.setattr(account, "_utc_now", lambda: now)
    db = ProfilesDB([{"id": "user-a"}])

    renewed = account._renew_lease(db, "user-a", "old-lease")

    assert renewed == account._iso(now)
    assert ("eq", "deletion_started_at", "old-lease") in db.query.filters
    assert db.query.update_payload == {"deletion_started_at": account._iso(now)}


def test_renew_lease_fails_if_another_worker_has_taken_ownership(monkeypatch):
    monkeypatch.setattr(account, "_utc_now", lambda: account.datetime(2026, 12, 21, tzinfo=account.timezone.utc))
    db = ProfilesDB([])

    with pytest.raises(RuntimeError, match="account_deletion_lease_lost"):
        account._renew_lease(db, "user-a", "stale-lease")


def test_storage_cleanup_rejects_paths_outside_the_users_prefix(monkeypatch):
    class FilesQuery:
        def select(self, *_args):
            return self

        def eq(self, *_args):
            return self

        def execute(self):
            return SimpleNamespace(data=[{
                "bucket_id": account.BUCKET,
                "object_path": "user-b/private.txt",
            }])

    class DB:
        def table(self, name):
            assert name == "user_files"
            return FilesQuery()

    monkeypatch.setattr(account, "_renew_lease", lambda *_args: "lease-2")

    with pytest.raises(RuntimeError, match="user_file_storage_scope_violation"):
        account._remove_user_storage(DB(), "user-a", "lease-1")


def test_storage_cleanup_removes_only_valid_owner_scoped_objects(monkeypatch):
    removed = []

    class FilesQuery:
        def select(self, *_args):
            return self

        def eq(self, *_args):
            return self

        def execute(self):
            return SimpleNamespace(data=[
                {"bucket_id": account.BUCKET, "object_path": "user-a/a.txt"},
                {"bucket_id": account.BUCKET, "object_path": "user-a/folder/b.txt"},
            ])

    class StorageBucket:
        def remove(self, paths):
            removed.extend(paths)

    class Storage:
        def from_(self, bucket):
            assert bucket == account.BUCKET
            return StorageBucket()

    class DB:
        storage = Storage()

        def table(self, name):
            assert name == "user_files"
            return FilesQuery()

    monkeypatch.setattr(account, "_renew_lease", lambda _db, _uid, lease: lease + "-renewed")

    result = account._remove_user_storage(DB(), "user-a", "lease")

    assert result == "lease-renewed-renewed"
    assert removed == ["user-a/a.txt", "user-a/folder/b.txt"]


def test_auth_user_deletion_is_idempotent_when_auth_user_is_already_missing():
    class Admin:
        def get_user_by_id(self, _user_id):
            error = RuntimeError("User not found")
            error.status = 404
            raise error

        def delete_user(self, _user_id):
            raise AssertionError("delete_user must not run for a missing user")

    db = SimpleNamespace(auth=SimpleNamespace(admin=Admin()))
    account._delete_auth_user(db, "user-a")


def test_auth_user_deletion_propagates_non_not_found_errors():
    class Admin:
        def get_user_by_id(self, _user_id):
            raise RuntimeError("provider unavailable")

        def delete_user(self, _user_id):
            raise AssertionError("delete_user must not run")

    db = SimpleNamespace(auth=SimpleNamespace(admin=Admin()))
    with pytest.raises(RuntimeError, match="provider unavailable"):
        account._delete_auth_user(db, "user-a")
