from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
PREFLIGHT = (ROOT / "scripts/verify_pending_production_migrations.sql").read_text(encoding="utf-8")
RECONCILIATION = (
    ROOT / "docs/release/PRODUCTION_MIGRATION_RECONCILIATION_2026-12-21.md"
).read_text(encoding="utf-8")


def test_production_migration_preflight_is_read_only():
    sql = re.sub(r"--[^\n]*", "", PREFLIGHT).strip().lower()
    assert sql.startswith("with ")
    assert "select jsonb_build_object" in sql
    assert not re.search(r"(?im)^\s*(insert|update|delete|alter|drop|create|grant|revoke|truncate|call)\b", sql)


def test_preflight_covers_all_three_drift_versions_and_rpc_security():
    for version in ("20261022000000", "20261221142229", "20261221142238"):
        assert version in PREFLIGHT
    assert "locks_run_before_step_mutation" in PREFLIGHT
    assert "has_function_privilege" in PREFLIGHT
    assert "total_sessions" in PREFLIGHT
    assert "total_session_time" in PREFLIGHT


def test_reconciliation_excludes_bootstrap_from_existing_production():
    assert "Do not apply" in RECONCILIATION
    assert "The two required incremental migrations were applied successfully" in RECONCILIATION
    assert "clean-install bootstrap" in RECONCILIATION
