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


def test_task_run_mutations_lock_owner_run_before_step_writes():
    migration = (
        ROOT / "supabase/migrations/20261220220000_serialize_twin_task_run_state_transitions.sql"
    ).read_text(encoding="utf-8").lower()

    for function_name in (
        "claim_next_twin_task_step",
        "transition_twin_task_step",
        "resolve_twin_task_approval_step",
        "cancel_twin_task_run",
    ):
        marker = f"create or replace function public.{function_name}"
        assert marker in migration
        function_sql = migration.split(marker, 1)[1].split("\n$$;", 1)[0]
        assert "for update" in function_sql
        assert function_sql.index("for update") < function_sql.index("update public.twin_task_steps")

    cancel_sql = migration.split(
        "create or replace function public.cancel_twin_task_run", 1
    )[1].split("\n$$;", 1)[0]
    assert "for update of a" in cancel_sql
    assert "a.status in ('executing', 'executed')" in cancel_sql
    assert "status = 'cancelled'" in cancel_sql


def test_task_runtime_security_definer_functions_pin_empty_search_path():
    migration = (
        ROOT / "supabase/migrations/20261220220000_serialize_twin_task_run_state_transitions.sql"
    ).read_text(encoding="utf-8").lower()
    assert migration.count("set search_path = ''") == 4
    assert "set search_path = public" not in migration
