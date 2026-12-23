from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SMOKE_TEST = ROOT / "scripts/verify_session_stats_trigger.sql"
WORKFLOW = (ROOT.parents[1] / ".github/workflows/ci.yml").read_text(encoding="utf-8")


def test_session_stats_trigger_smoke_test_is_transactional():
    sql = SMOKE_TEST.read_text(encoding="utf-8")
    assert sql.lstrip().startswith("--")
    assert "BEGIN;" in sql
    assert "ROLLBACK;" in sql
    assert "total_sessions" in sql
    assert "total_session_time" in sql
    assert "started_at + interval '120 seconds'" in sql
    assert "session_stats_trigger_contract_failed" in sql


def test_clean_rebuild_ci_runs_session_stats_trigger_smoke_test():
    assert "scripts/verify_session_stats_trigger.sql" in WORKFLOW
    assert "Verify living-session duration and statistics triggers" in WORKFLOW
