"""Supabase configuration must fail closed on access, not module import."""
import pytest


def test_missing_supabase_configuration_fails_on_first_database_use(monkeypatch):
    from app.infrastructure.database import supabase_client

    monkeypatch.setattr(supabase_client, "SUPABASE_URL", None)
    monkeypatch.setattr(supabase_client, "SUPABASE_SERVICE_KEY", None)
    monkeypatch.setattr(supabase_client, "_db", None)

    with pytest.raises(RuntimeError, match="SUPABASE_URL and SUPABASE_SERVICE_KEY are required"):
        supabase_client.get_service_role_db()
