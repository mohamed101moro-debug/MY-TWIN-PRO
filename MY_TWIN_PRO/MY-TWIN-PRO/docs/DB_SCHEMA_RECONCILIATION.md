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

Three older database ledger entries predate the current checked-in migration set and have no matching SQL file in this repository:

- `20261023205148_p0_lifecycle_columns_and_private_table_lockdown`
- `20261023205513_revoke_client_execute_rls_event_function`
- `20261023210130_p0_revoke_non_row_level_client_privileges`

Their effects are present in the live database, but their original SQL bodies were not recoverable from the connected migration-history interface. Do not fabricate historical SQL or re-run substitute migrations under those version numbers. Restore the originals from the team's migration backup/source-control history before attempting a full clean-room database reconstruction.

## Remaining production checks

- Supabase Auth leaked-password protection is still disabled; enable it in the Supabase Dashboard under Authentication password security.
- Authenticated file upload/download/delete has not yet been exercised with two distinct real accounts. The bucket is currently empty.
- Atomic lifecycle RPC behavior under real concurrent requests needs the dedicated staging production-gate test; do not use a real user's production identity for destructive/concurrency experiments.
- Google Play billing remains disabled until the verified service-account credential is configured.
- Android native Gradle/Kotlin compilation and physical-device UI tests remain release gates.


## Current production access model — 2026-12-20

The historical owner-policy notes above predate the current server-only data-plane hardening and must not be interpreted as the live policy state.

Live Supabase verification:
- 43/43 public base tables have RLS enabled.
- 0 public-schema policies remain.
- 0 direct table grants remain for anon/authenticated/PUBLIC.
- 301 service_role table grants remain for the FastAPI backend.
- 0 anon/authenticated/PUBLIC EXECUTE grants remain on public functions.
- The 11 public SECURITY DEFINER functions checked are executable by service_role only.
- The backend must derive the owner from the verified JWT and explicitly filter every table read/write. RLS is defense-in-depth; service_role bypasses it.

Do not restore direct client table access without reintroducing complete owner-scoped RLS policies and a dedicated review.
