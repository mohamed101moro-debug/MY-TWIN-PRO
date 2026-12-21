from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_full_migration_rebuild_gate_is_present_and_fail_closed():
    workflow = (ROOT.parents[1] / ".github/workflows/ci.yml").read_text()
    script = (ROOT / "scripts/verify_full_migration_rebuild.sh").read_text()
    assert "migration-rebuild:" in workflow
    assert "db reset --local" in workflow
    assert "backend/scripts/verify_account_data_inventory.py" in workflow
    assert "diff -u" in script
    assert "Missing public tables after clean rebuild" in script
    assert "RLS is not enabled after clean rebuild" in script
    assert "138|131|13|2|7|0" in script
    baseline = (ROOT / "supabase/migrations/20261022000000_core_schema_baseline.sql").read_text()
    assert "idx_purchase_history_user ON public.purchase_history(user_id)" in baseline


def test_bootstrap_migration_is_non_destructive_on_existing_production_schema():
    migration = (ROOT / "supabase/migrations/20261022000000_core_schema_baseline.sql").read_text()
    assert "to_regclass('public.profiles') IS NULL" in migration
    assert "CREATE TABLE IF NOT EXISTS public.profiles" in migration
    assert "mytwin.schema_bootstrap" in migration
    assert "CREATE POLICY" in migration
    assert "current_setting('mytwin.schema_bootstrap', true) = '1'" in migration


def test_session_stats_columns_match_existing_trigger_contract():
    migration = (ROOT / "supabase/migrations/20261221000000_twin_session_stats_columns.sql").read_text()
    assert "total_sessions bigint NOT NULL DEFAULT 0" in migration
    assert "total_session_time bigint NOT NULL DEFAULT 0" in migration
