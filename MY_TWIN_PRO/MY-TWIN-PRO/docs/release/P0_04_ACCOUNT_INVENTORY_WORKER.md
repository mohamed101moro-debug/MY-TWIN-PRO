# P0-04 — Account Inventory and Deletion Worker

**Status as of 2026-12-21:** implementation and CI schema gates verified; production activation is not authorized or deployed.

## Delivered

- Complete account-owned table inventory: 45 user-owned tables, plus the profile and shared gift-code cleanup contract.
- Read-only `verify_account_data_inventory.py` for schema, owner columns, primary keys, export ordering, RLS, and client grants.
- Fail-closed account export with secret redaction and temporary owner-scoped signed URLs for private files.
- Delayed deletion with a 30-day grace period, explicit restore flow, 30-minute worker lease, stale-lease recovery, storage namespace validation, dependency-safe deletion order, Auth deletion last, and profile deletion last.
- Android login/session-restore flow for pending-deletion accounts.
- P0 backend and frontend tests, including export, storage scope, and restore behavior.

## CI evidence

Latest full CI run: **#968 — success**.

- Backend: 274 passed, 21 warnings.
- Frontend: 36 passed across 9 suites.
- Android: generated app and `BillingModule` Kotlin compile succeeded.
- Clean Supabase rebuild: all 36 repository migrations applied to an empty local database.
- Schema contract: 47 public tables with RLS; 138 indexes; 131 constraints; 13 public functions; 2 public triggers; 7 event triggers; 0 public policies.
- Account inventory verifier: PASS on the rebuilt local database.
- A separate read-only production catalog comparison found no mismatch in the 45 account-owned tables, their primary keys, owner columns, or export-order columns.

## Explicitly not done

- The two approved incremental production migrations were applied; the clean-install bootstrap was not.
- No account-deletion worker was run against production.
- No Cron or scheduler was deployed.
- No production account was deleted or modified.

Production now records 35 migration versions. The two required incremental migrations were applied and reconciled to the repository filenames. The only intentionally unapplied version is `20261022000000`, the clean-install core schema bootstrap; do not apply it to the existing production database.

## Remaining operational gates

1. Keep the clean-install bootstrap excluded from existing production.
2. Perform a controlled staging lifecycle test with a dedicated test account and private test file.
3. Only after those checks, separately approve deployment of the one-shot worker and its scheduler.
4. Supabase Leaked Password Protection is not included in the Free plan; do not upgrade or incur cost without approval.

The code/CI gate is not the same as production activation. Keep the worker and scheduler disabled until the operational gates above are approved.
