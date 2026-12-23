# Phase 2 — Database Schema and Migration Reconciliation

**Project:** `nckgqvpocawknhkruhip`  
**Evidence snapshot:** 2026-12-19  
**Status:** migration ledger reconciled; full schema/authorization matrix still open.

## 1. Migration ledger reconciliation

A read of the Supabase migration ledger for the configured MyTwin project returned **26 applied migration versions**. The recursive Git tree for `main` contains **26 SQL migration files** under `supabase/migrations/`.

The ordered versions and names match exactly:

| Version | Migration |
|---|---|
| 20261023205148 | p0_lifecycle_columns_and_private_table_lockdown |
| 20261023205513 | revoke_client_execute_rls_event_function |
| 20261023210130 | p0_revoke_non_row_level_client_privileges |
| 20261219021821 | private_user_file_storage |
| 20261219022057 | secure_trigger_search_paths_and_fk_indexes |
| 20261219022137 | deduplicate_profiles_rls_policies |
| 20261219131519 | align_billing_goals_usage_referrals |
| 20261219131801 | atomic_referral_redemption |
| 20261219132236 | action_approvals |
| 20261219132239 | persistent_trial_eligibility |
| 20261219132242 | user_sensor_consents |
| 20261219132245 | purchase_token_claims_contract |
| 20261219143519 | atomic_daily_feature_usage |
| 20261219152017 | optimize_owner_scoped_rls_policies |
| 20261219153057 | s2_add_last_life_intention |
| 20261219153100 | s3_lifecycle_meaning_contract |
| 20261219153103 | s4_cognitive_continuity |
| 20261219153107 | s5_5_2_atomic_lifecycle_commit |
| 20261219153112 | s5_5_core_hardening |
| 20261219153115 | s6a_entity_identity_foundation |
| 20261219153120 | s6a2_canonical_user_id |
| 20261219153123 | account_lifecycle_status |
| 20261219153204 | secure_lifecycle_identity_tables |
| 20261219153308 | revoke_client_execute_lifecycle_rpcs |
| 20261219153509 | persistent_task_runtime |
| 20261219153826 | harden_task_runtime_relations |

**Conclusion:** repository migration filenames/versions and the live Supabase migration ledger are aligned at 26/26 in this snapshot. This verifies migration-history alignment only; it does not prove that every live column, constraint, index, policy, trigger, function body or grant is semantically identical to the SQL source.

The three October 2026 P0 migration source files are present in the repository and their versions are present in the live ledger. They were not re-applied.

## 2. Database objects referenced by inspected runtime code

The inspected backend source directly references at least these public tables:

- `profiles` — profile identity, tier, last-active and other account state.
- `working_memory` — recent memory activity / chat opening context.
- `daily_usage` — per-user daily feature usage.
- `purchase_history` — purchase lookup in economy/trial logic.

Other route/service modules and migrations introduce additional objects, but this pass does not infer a complete table inventory from these four references.

## 3. Ownership and authorization observations

- The inspected chat, memories, profile, files, Twin Eye, agent approvals, agent runs, consent and economy routes use authenticated-user dependencies at the route boundary.
- The profile update path filters the row by the authenticated user ID.
- File list/download/delete operations pass the authenticated user ID into the storage service.
- Agent approval and task-run services receive the authenticated user ID as an explicit owner scope.
- The UI's local filtering of device sensor fields is not sufficient authorization. The server must independently validate consent for each protected scope and reject stale/revoked consent.
- Query-string `user_id` parameters seen in frontend memory and session verification requests must not override authenticated identity.

These are source-level observations, not a substitute for inspecting live RLS policies, grants and RPC execution privileges.

## 4. Database inspection limitation

The Supabase migration-list operation succeeded. A subsequent read-only SQL catalog query was rejected by the connected tool as an ineligible linked-account error. Therefore this snapshot does **not** claim to have inspected live `information_schema.columns`, foreign keys, `pg_policies`, table grants, function privileges or function security modes.

No database DDL, data mutation, migration application or destructive operation was performed during this inspection.

## 5. Required final schema matrix

The remaining Phase 2 database work must produce a generated, evidence-backed matrix with:

1. Every table and view in the exposed schemas.
2. Columns, types, nullability, defaults and primary keys.
3. Foreign keys and cardinality.
4. RLS enabled/forced state and every policy's command, roles, USING and WITH CHECK expressions.
5. Table/view grants for anon, authenticated and service roles.
6. RPC/function signatures, SECURITY DEFINER/INVOKER state, search_path and EXECUTE grants.
7. Storage buckets and object policies.
8. Mapping from each route/service to the exact tables/columns/RPCs it reads or writes.
9. Tests covering owner isolation, forbidden cross-user reads/writes, revocation, missing rows, retries and failure paths.

## 6. Phase 2 status

- Migration history alignment: **verified 26/26**.
- Runtime entrypoint and router registration: **source mapped**.
- Core frontend-to-route contracts: **partially mapped**.
- Complete live schema and RLS/GRANT/RPC inventory: **not verified**.
- Full screen/capability-to-database traceability: **not complete**.
- Phase 2 overall: **OPEN**; do not mark complete until the missing evidence above is collected and checked in.
