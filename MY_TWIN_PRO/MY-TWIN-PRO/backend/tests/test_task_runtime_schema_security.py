from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_task_runtime_schema_enforces_owner_and_approval_references():
    migration = (
        ROOT / "supabase/migrations/20261219153826_harden_task_runtime_relations.sql"
    ).read_text(encoding="utf-8").lower()
    assert "foreign key (run_id, user_id)" in migration
    assert "references public.twin_task_runs(id, user_id)" in migration
    assert "foreign key (approval_id)" in migration
    assert "references public.action_approvals(id)" in migration
    assert "force row level security" in migration
    assert "(select auth.uid()) = user_id" in migration
    assert "revoke all on table public.twin_task_runs, public.twin_task_steps from public, anon, authenticated" in migration
