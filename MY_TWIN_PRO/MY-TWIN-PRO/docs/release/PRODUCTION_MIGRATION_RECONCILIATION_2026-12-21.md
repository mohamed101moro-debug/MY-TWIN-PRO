# Production Migration Reconciliation — 2026-12-21

**Repository:** `mohamed101moro-debug/MY-TWIN-PRO`  
**Branch:** `main`  
**Audited main head:** `7dba87dbb4b3403262fdb16ac73f5f6e0f364d3e`  
**Supabase project:** `nckgqvpocawknhkruhip`  
**Execution performed:** read-only catalog and migration-ledger queries only.

## Executive result

The repository has **36** SQL migrations in `supabase/migrations`; the production migration ledger has **33** applied versions. The three repository versions absent from the production ledger are:

| Version | Classification | Production decision |
|---|---|---|
| `20261022000000` | Clean-install core schema bootstrap | **Do not apply to existing production** |
| `20261220220000` | Serialize task-run state transitions | Apply only after staging validation and explicit production change approval |
| `20261221000000` | Add Twin session statistics columns | Apply only after staging validation and explicit production change approval |

No migration was applied during this audit.

## 1. Bootstrap baseline — explicitly excluded from production

File: `supabase/migrations/20261022000000_core_schema_baseline.sql`

This is a clean-install bootstrap, not an incremental production migration. It sets `mytwin.schema_bootstrap` based on whether `public.profiles` exists. On an existing production database, `profiles` exists, so the bootstrap flag is false.

The file still executes its `CREATE TABLE IF NOT EXISTS` and index statements, but its conditional security block does not enable RLS or create the bootstrap policies/event trigger. If any baseline table were absent, applying this file could create it without the baseline security setup. It must not be used to reconcile the existing production ledger.

The correct baseline proof is the CI clean-database rebuild, not replaying the bootstrap into production.

## 2. Task-run transition serialization — required production correction

File: `supabase/migrations/20261220220000_serialize_twin_task_run_state_transitions.sql`

The production catalog contains all four expected RPC signatures, but their live definitions are the older implementations. They do not consistently acquire the owner-scoped `twin_task_runs` row lock before mutating step/approval state.

The repository migration updates these four paths:

- `claim_next_twin_task_step`
- `transition_twin_task_step`
- `resolve_twin_task_approval_step`
- `cancel_twin_task_run`

The migration serializes run mutations on the owner-scoped run row and protects cancellation from reporting success while a step claim is proceeding.

**Existing production privilege state is already restrictive and must be preserved:**

- `anon`: no EXECUTE
- `authenticated`: no EXECUTE
- `service_role`: EXECUTE

All four current production functions are SECURITY DEFINER and have a fixed `search_path=public, pg_temp`. The migration repeats explicit REVOKE/GRANT statements to preserve the intended boundary.

**CI evidence:** run #968 applied this migration to a disposable local database and ran the dedicated cancellation-vs-claim concurrency check. The check verified that cancellation obtains the run lock first and a concurrent claim returns NULL after cancellation. This is not evidence that production has the new function definitions; the live catalog audit confirms it does not yet.

## 3. Session statistics columns — confirmed live runtime defect

File: `supabase/migrations/20261221000000_twin_session_stats_columns.sql`

The production database is missing both columns:

- `public.twin_internal_states.total_sessions`
- `public.twin_internal_states.total_session_time`

However, production already has the enabled `trg_update_session_stats` trigger on `public.living_sessions`, firing when `ended_at` changes from NULL to non-NULL. Its `update_twin_session_stats()` function references both missing columns.

Therefore, completing a living session can fail when the AFTER UPDATE trigger attempts to update the Twin counters. The migration adds both columns as `bigint NOT NULL DEFAULT 0` and documents them. It does not delete or rewrite existing rows.

This is a production schema/function mismatch, not merely a missing migration-ledger entry.

## 4. Safe application order

After a dedicated staging database is available and the staging tests pass, the only candidate production migrations from this reconciliation are:

1. `20261220220000_serialize_twin_task_run_state_transitions.sql`
2. `20261221000000_twin_session_stats_columns.sql`

Do **not** apply `20261022000000_core_schema_baseline.sql` to production.

Before applying either candidate:

- Confirm a recoverable backup/PITR point and record the current migration ledger.
- Confirm the exact target project and database identity from the operator environment.
- Run the read-only preflight in `scripts/verify_pending_production_migrations.sql`.
- Apply the two candidate migrations through the repository's controlled Supabase migration workflow, not by copying ad-hoc SQL into an editor.
- Stop if the target ledger or schema differs from this report.

After application, rerun the preflight and require:

- Both candidate versions present in the migration ledger.
- All four task RPCs lock the owner-scoped run row before step mutation.
- All four RPCs remain SECURITY DEFINER with fixed search path.
- `anon` and `authenticated` still have no EXECUTE; `service_role` retains EXECUTE.
- Both session statistics columns exist.
- Both living-session triggers remain enabled.
- A controlled session-completion smoke test succeeds in staging.

## 5. Staging and account lifecycle validation

No dedicated staging database connection is currently available through the connected project. The CI disposable local Supabase database has already validated clean rebuild and the task cancellation/claim race, but it is not a substitute for a staging environment connected to the production-shaped project.

The account lifecycle worker remains disabled. Do not run account deletion against production or deploy a Cron/scheduler until a dedicated staging account and private test file have passed the full request → grace period → restore / expiry → cleanup path, including storage ownership, retry, and failure recovery.

## 6. Audit artifact

Run the following read-only SQL using a secure operator connection:

```bash
psql "$SUPABASE_DB_URL" --set ON_ERROR_STOP=1 \
  --file scripts/verify_pending_production_migrations.sql
```

The query reads only the migration ledger and PostgreSQL catalog metadata. It does not read customer records or mutate database state.

**Current disposition:** two forward migrations are pending a staging rehearsal and explicit production authorization; the bootstrap baseline is permanently excluded from the existing-production migration queue. No production migration, worker, or scheduler was changed by this review.
