# Supabase migration source recovery

Date: 2026-12-19
Target Supabase project: `nckgqvpocawknhkruhip`

## Purpose

Restore the three historical migration source files that were already recorded as applied in the production database but were absent from the Git repository. This change restores source history only. It does not apply, re-run, or modify any production migration.

## Source of truth and recovery method

The SQL was read from the production project's `supabase_migrations.schema_migrations` rows, specifically the `statements` array, matching each exact `version` and `name`. The restored files preserve the statement text and original version identifiers.

| Version | Name | Source row |
|---|---|---|
| `20261023205148` | `p0_lifecycle_columns_and_private_table_lockdown` | Exact version/name match |
| `20261023205513` | `revoke_client_execute_rls_event_function` | Exact version/name match |
| `20261023210130` | `p0_revoke_non_row_level_client_privileges` | Exact version/name match |

## Important operational constraints

- These versions are already applied in the target production database.
- Do not run these files against production again.
- Do not rename their version prefixes.
- The source ledger rows reported `rollback = NULL`; no rollback SQL was recovered or fabricated.
- The files belong in `supabase/migrations` so repository history can represent the already-applied production state and future migration audits can compare versions.
- A clean-room rebuild still depends on the complete ordered migration history and any external Supabase-managed prerequisites. Restoring these three files alone is not proof that a fresh database can be rebuilt successfully.

## Verified live effects at recovery time

The production database inspection confirmed:

- `public.profiles` contains `status`, `deleted_at`, and `deletion_started_at`.
- RLS is enabled on `public.twin_internal_states`, `public.twin_events`, and `public.identity_versions`.
- Direct client table privileges were absent for `anon` and `authenticated` on those protected tables.
- The `ensure_rls` event trigger is enabled and references `public.rls_auto_enable()`.
- The current `rls_auto_enable()` definition includes RLS activation and revocation of non-row-level client grants for newly created public tables.
- Direct execute privilege on `rls_auto_enable()` is not granted to `anon` or `authenticated`.

These are live-state observations, not claims that the application has completed every account-deletion workflow. Application-level lifecycle usage requires separate code-path and integration tests.

## Validation required before merge

1. Verify each restored file's contents against the corresponding production `statements` array.
2. Verify the three versions are present exactly once in the repository and in the production migration ledger.
3. Run repository CI and migration-history consistency checks.
4. Confirm the migration diff is empty for the production project; do not execute these historical migrations.
