# Production Migration Reconciliation — 2026-12-21

**Repository:** `mohamed101moro-debug/MY-TWIN-PRO`  
**Branch:** `main`  
**Supabase project:** `nckgqvpocawknhkruhip`

## Final disposition

The repository contains 36 SQL migration files. Production now records 35 applied migration versions. The two required incremental migrations were applied successfully and their repository filenames were aligned to the versions recorded by Supabase:

- `20261221142229_serialize_twin_task_run_state_transitions.sql`
- `20261221142238_twin_session_stats_columns.sql`

The only repository-only version is `20261022000000_core_schema_baseline.sql`. This is a clean-install bootstrap and is intentionally **not** applied to the existing production database. It remains in the repository because a fresh database requires it.

## Task runtime serialization

The four production RPCs were updated: `claim_next_twin_task_step`, `transition_twin_task_step`, `resolve_twin_task_approval_step`, and `cancel_twin_task_run`.

The read-only catalog preflight confirms that all four exist, are SECURITY DEFINER, use fixed `search_path=public, pg_temp`, acquire the owner-scoped run lock before step mutation, deny EXECUTE to `anon` and `authenticated`, and retain EXECUTE for `service_role`.

## Living-session statistics

Production now contains `total_sessions bigint NOT NULL DEFAULT 0` and `total_session_time bigint NOT NULL DEFAULT 0` on `public.twin_internal_states`. The existing `trg_session_duration` and `trg_update_session_stats` triggers remain enabled. This fixes the schema/function mismatch that could make session completion fail.

## Bootstrap decision

Do not apply `20261022000000_core_schema_baseline.sql` to an existing production database. It is retained for clean-install rebuilds and remains the first migration when building a new database from zero.

## Verification and remaining release gates

- Production migration ledger: 35 applied versions, matching all non-bootstrap repository migrations.
- Read-only preflight: all four task RPCs satisfy lock/security checks; both statistics columns exist; both triggers are enabled.
- No customer rows were read or modified as part of the catalog preflight.
- CI run for the current main head remains the authority for clean rebuild, backend, frontend, Android, and transactional session-trigger smoke-test status.
- Account deletion worker and Cron remain disabled; no production account was deleted.
- Staging lifecycle testing and operational worker activation remain separate release gates.
