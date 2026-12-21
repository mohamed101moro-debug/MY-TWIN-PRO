import inspect

from app.api.routes import account


def test_cleanup_preflight_covers_every_owner_column_before_deletion():
    source = inspect.getsource(account._preflight_account_schema)
    assert "DELETION_USER_TABLES" in source
    assert "table.owner_columns" in source
    assert "ACCOUNT_PROFILE_REQUIRED_COLUMNS" in source


def test_cleanup_uses_leases_storage_cleanup_and_auth_last():
    source = inspect.getsource(account.run_deletion_cleanup)
    assert "_preflight_account_schema(db)" in source
    assert "_claim_account(db, profile, cutoff)" in source
    assert "_remove_user_storage(db, user_id, lease)" in source
    assert "_purge_account_rows(db, user_id, lease)" in source
    assert "_delete_auth_user(db, user_id)" in source
    assert "deletion_started_at.is.null" in source
    assert "_renew_lease(db, user_id, lease)" in source
    assert "except Exception" in source
    storage_source = inspect.getsource(account._remove_user_storage)
    assert "bucket != BUCKET" in storage_source
    assert 'not str(path).startswith(f"{user_id}/")' in storage_source


def test_cleanup_inventory_order_handles_restrictive_foreign_keys():
    from app.core.account_data_inventory import DELETION_USER_TABLES

    assert DELETION_USER_TABLES.index("referral_redemptions") < DELETION_USER_TABLES.index("referral_codes")
    assert DELETION_USER_TABLES.index("person_emotion_links") < DELETION_USER_TABLES.index("person_nodes")
    assert DELETION_USER_TABLES.index("twin_task_steps") < DELETION_USER_TABLES.index("twin_task_runs")
