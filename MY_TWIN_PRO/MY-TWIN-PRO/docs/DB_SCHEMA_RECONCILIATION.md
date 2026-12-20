# Supabase schema reconciliation — 2026-12-19

Target project: `nckgqvpocawknhkruhip` (My Twin).

## Applied and verified during this session

- Added S2/S3/S4 continuity columns to `public.twin_internal_states`.
- Added `public.lifecycle_intention_receipts` and the atomic `commit_twin_life_intention(uuid,...)` RPC.
- Added `public.twin_entity_identity` and `ensure_twin_entity_identity(uuid)`.
- Converted lifecycle receipt `user_id` to the canonical Supabase Auth UUID.
- Applied the account lifecycle contract. Existing profile rows were all `active` before the constraint was applied.
- Added `public.twin_task_runs` and `public.twin_task_steps`, plus the five service-role-only task runtime RPCs.
- Hardened task DAG ownership with a composite `(run_id, user_id)` foreign key, an approval foreign key, FORCE RLS, cached `auth.uid()` owner policies, and service-role-only writes.
- Secured lifecycle and identity tables with RLS + FORCE RLS, revoked direct client table privileges, and linked their owner IDs to `auth.users(id)` with cascade deletion.
- Revoked direct `anon` and `authenticated` execution of lifecycle SECURITY DEFINER RPCs. Database privilege checks now return false for both client roles and true for `service_role`.
- Private file bucket `mytwin-private-files` exists, is not public, and has a 20 MiB object limit.
- Owner-scoped RLS policies were optimized for the six affected tables.

## Migration history policy

The `supabase/migrations` filenames for the lifecycle, task-runtime, billing, referral, consent, and usage migrations now use the exact versions recorded by Supabase. This prevents the CLI from treating already-applied connector migrations as new pending migrations.

Three earliest migration versions have matching filenames in the branch, but the exact original SQL bodies applied to production have not been independently verified from the migration-history interface:

- `20261023205148_p0_lifecycle_columns_and_private_table_lockdown` is alter-only and assumes `public.profiles`, `public.twin_internal_states`, `public.twin_events` and `public.identity_versions` already exist.
- `20261023205513_revoke_client_execute_rls_event_function` assumes `public.rls_auto_enable()` already exists.
- `20261023210130_p0_revoke_non_row_level_client_privileges` hardens existing public tables and defines the event-trigger function, but does not create the application base schema.

These version-named files are not a clean-room bootstrap. Their presence and matching version numbers do not prove that they reproduce the original applied bodies or create the base tables. Do not invent a baseline or claim a full migration replay. Restore the verified original migration source or a reviewed schema snapshot before attempting a full clean-room database reconstruction.

## Remaining production checks

- Supabase Auth leaked-password protection is still disabled; enable it in the Supabase Dashboard under Authentication password security.
- Authenticated file upload/download/delete has not yet been exercised with two distinct real accounts. The bucket is currently empty.
- Atomic lifecycle RPC behavior under real concurrent requests needs the dedicated staging production-gate test; do not use a real user's production identity for destructive/concurrency experiments.
- Google Play billing remains disabled until the verified service-account credential is configured.
- Android native Gradle/Kotlin compilation and physical-device UI tests remain release gates.
