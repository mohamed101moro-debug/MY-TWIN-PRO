import pytest

from app.api.routes.account import _sanitize_export_value
from app.core.account_data_inventory import ACCOUNT_TABLES, EXPORT_TABLES


def test_export_inventory_covers_every_deletion_owned_table():
    assert {table.name for table in EXPORT_TABLES.values()} == set(ACCOUNT_TABLES)
    assert "referral_redemptions" in EXPORT_TABLES
    assert any(table.name == "user_files" for table in EXPORT_TABLES.values())
    assert "purchase_token_claims" in EXPORT_TABLES


def test_export_sanitizer_removes_nested_credentials_but_keeps_user_data():
    source = {
        "email": "person@example.test",
        "name": "MyTwin",
        "push_token": "device-secret",
        "nested": {
            "refresh_token": "refresh-secret",
            "note": "keep this",
            "purchase_token": "purchase-secret",
        },
    }
    result = _sanitize_export_value(source)
    assert result == {
        "email": "person@example.test",
        "name": "MyTwin",
        "nested": {"note": "keep this"},
    }


def test_export_file_rows_receive_owner_scoped_temporary_download_urls(monkeypatch):
    from app.api.routes import account

    calls = []

    def fake_signed_url(user_id, file_id, expires_in):
        calls.append((user_id, file_id, expires_in))
        return {"id": file_id, "url": f"https://storage.invalid/{file_id}", "expires_in": expires_in}

    monkeypatch.setattr(account.file_storage, "signed_download_url", fake_signed_url)
    rows = account._attach_export_file_urls("user-a", [{"id": "file-1", "file_name": "notes.txt"}])

    assert calls == [("user-a", "file-1", 3600)]
    assert rows[0]["download_url"] == "https://storage.invalid/file-1"
    assert rows[0]["download_url_expires_at"]


def test_export_file_link_limit_fails_closed(monkeypatch):
    from fastapi import HTTPException
    from app.api.routes import account

    monkeypatch.setattr(
        account.file_storage,
        "signed_download_url",
        lambda *_args, **_kwargs: {"url": "https://storage.invalid/file", "expires_in": 3600},
    )
    rows = [{"id": f"file-{index}"} for index in range(account.EXPORT_MAX_FILE_LINKS + 1)]
    with pytest.raises(HTTPException) as error:
        account._attach_export_file_urls("user-a", rows)
    assert error.value.status_code == 413


def test_export_route_is_fail_closed_and_owner_scoped():
    import inspect
    from app.api.routes.account import export_all_data, _fetch_export_table

    route_source = inspect.getsource(export_all_data)
    query_source = inspect.getsource(_fetch_export_table)
    assert "تعذر إكمال تصدير البيانات" in route_source
    assert "except Exception" in route_source
    assert ".eq(owner_filter[0], user_id)" in query_source
    assert ".range(offset, offset + EXPORT_PAGE_SIZE - 1)" in query_source
    assert "table.primary_key" in query_source
    assert "_attach_export_file_urls" in route_source
    assert '"file_export"' in route_source
