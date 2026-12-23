# MyTwin Account Lifecycle and Operations

**Operational baseline:** 2026-12-21  
**Implementation status:** code and CI gates verified; production worker remains intentionally disabled.

## 1. Account state model

The application uses two persisted profile states for this lifecycle:

- `active`: normal authenticated API access.
- `pending_deletion`: access to normal user APIs is denied; restoration is allowed only while the grace period is valid and the deletion worker has not claimed the account.

A deletion request sets `deleted_at` to 30 days in the future and leaves `deletion_started_at` null. The worker uses `deletion_started_at` as a 30-minute lease. The profile remains `pending_deletion` while the worker operates; the implementation does not invent separate `deletion_in_progress` or `deletion_failed` states.

## 2. Authentication and restoration

- `POST /api/auth/signup` never falls back to password login when Supabase signup returns no session. Email confirmation remains owned by Supabase Auth.
- `POST /api/auth/login` returns `restore_required` for a pending-deletion account and does not treat that account as active.
- `GET /api/auth/pending-deletion` is protected by `get_pending_deletion_user_id`; it only exposes restoration status while the grace period is valid and no cleanup lease is held.
- The Android session-restore screen offers an explicit restore action.
- `POST /api/account/restore` clears the pending-deletion fields only if the account is still unclaimed. A worker/restore race fails closed.

All ordinary authenticated routes must use the shared current-user dependencies, which validate the Supabase token and require an active profile.

## 3. Account export

`GET /api/account/export` is owner-scoped and fail-closed:

- Includes the profile and all 45 inventoried user-owned tables.
- Redacts credential-like values, push tokens, purchase tokens, and fingerprint secrets.
- Uses deterministic ordering with primary-key tie-breakers and bounded range pagination.
- Fails the whole export rather than returning a partial result when a table read fails or a per-table limit is exceeded.
- File metadata includes owner-scoped signed download URLs, valid for one hour. The export refuses more than 1,000 file links in one response.

The file URLs are temporary bearer links; the recipient must download the files before expiry.

## 4. Deletion worker

The worker is a one-shot process, not an application-startup task:

```bash
cd backend
python -m scripts.run_account_cleanup
```

Before processing any account, it verifies the lifecycle columns, every owner column in the deletion inventory, the file-storage references, and the shared gift-code reference. It then:

1. Claims a due account with a 30-minute lease.
2. Validates every file belongs to the account namespace and the approved private bucket.
3. Removes private storage objects in bounded batches.
4. Deletes user-owned rows in foreign-key-safe order.
5. Clears the account's shared gift-code redemption pointer.
6. Deletes the Supabase Auth user.
7. Deletes the profile last, only while holding the same lease.

Failures are surfaced to the scheduler. A failed account remains pending with its lease; stale leases become eligible for retry after 30 minutes. The worker is not invoked by application startup.

**Production status:** the worker has not been run against production and no Cron/scheduler has been deployed.

## 5. Read-only schema verification

The verifier is read-only and checks the live catalog contract for the account inventory:

```bash
SUPABASE_DB_URL='postgresql://…' python backend/scripts/verify_account_data_inventory.py
```

Do not put a production DSN in source control or CI logs. The verifier checks table existence, RLS, primary keys, owner columns, export-order columns, profile lifecycle fields, and client-role grants. Policy predicate review remains a separate security review.

## 6. Clean database rebuild proof

CI job **Full Supabase migration rebuild from an empty database**:

- Starts a disposable local Supabase stack without auto-applying repository migrations.
- Applies all 36 repository migrations to the empty database.
- Verifies 47 public tables with RLS, the private file bucket, profile lifecycle columns, and catalog counts against the production snapshot: 138 indexes, 131 constraints, 13 public functions, 2 public triggers, 7 event triggers, and 0 public policies.
- Runs `verify_account_data_inventory.py` against that rebuilt database.

CI run **#968** completed successfully. This is proof of clean local rebuildability; it is not proof that production migrations were applied.

## 7. Production migration reconciliation

The repository contains 36 migration files. Production now records 35 applied migration versions, matching every incremental migration in the repository. The only intentionally unapplied file is `20261022000000`, the clean-install core schema baseline. It is retained for rebuilding an empty database and must not be replayed into an existing production database.

The task-runtime serialization migration and living-session statistics migration were applied to production and their repository filenames were aligned with the versions recorded in Supabase. A read-only preflight confirmed the four RPC lock/security contracts, both statistics columns, and both enabled living-session triggers.

The clean-install baseline remains part of CI's empty-database rebuild. Production migration completion is separate from CI rebuild proof.

The account deletion worker remains disabled. No Cron/scheduler was deployed and no production account was deleted. Staging lifecycle testing is still required before worker activation.
