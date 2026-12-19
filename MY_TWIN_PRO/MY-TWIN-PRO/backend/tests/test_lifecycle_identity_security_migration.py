from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "supabase" / "migrations"


def test_lifecycle_identity_tables_are_private_and_service_role_only():
    migration = (
        MIGRATIONS / "20261219153204_secure_lifecycle_identity_tables.sql"
    ).read_text(encoding="utf-8").lower()
    assert "enable row level security" in migration
    assert "force row level security" in migration
    assert "revoke all on table public.lifecycle_intention_receipts from public, anon, authenticated" in migration
    assert "revoke all on table public.twin_entity_identity from public, anon, authenticated" in migration
    assert "references auth.users(id) on delete cascade" in migration


def test_lifecycle_security_definer_rpcs_are_not_client_callable():
    migration = (
        MIGRATIONS / "20261219153308_revoke_client_execute_lifecycle_rpcs.sql"
    ).read_text(encoding="utf-8").lower()
    assert "revoke all on function public.commit_twin_life_intention" in migration
    assert "from public, anon, authenticated" in migration
    assert "revoke all on function public.ensure_twin_entity_identity" in migration
    assert "to service_role" in migration
