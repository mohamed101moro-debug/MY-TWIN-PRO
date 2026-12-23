# Phase 2 — Live database contract and access audit

**Audit date:** 2026-12-20  
**Repository branch:** `main`  
**Repository HEAD inspected:** `cfa1001bda073e054754b701cb3e2dc5e5417d67`  
**Supabase project:** `nckgqvpocawknhkruhip`  
**Scope:** read-only catalog, migration ledger, RLS policy and client grant inspection. No DDL or user data was changed.

## 1. Live schema inventory

The connected production database returned:

| Measure | Observed |
|---|---:|
| Public base tables | 43 |
| Public columns | 435 |
| Foreign-key constraints | 33 |
| Public RLS policies | 36 |
| Tables with RLS enabled | 43 |
| Tables with FORCE ROW LEVEL SECURITY | 4 |

RLS is enabled on every public base table observed. Four tables have FORCE RLS: `lifecycle_intention_receipts`, `twin_entity_identity`, `twin_task_runs`, and `twin_task_steps`.

The inventory is live catalog evidence, not a substitute for semantic review of every column or business relationship. The 33 FK constraints are the database-declared relationships; application-level references not enforced by foreign keys must be separately documented by the owning feature.

## 2. RLS and client grants — material finding

Twenty-one RLS-enabled public tables currently have **zero policies** while catalog grants still include both `anon` and `authenticated` (eight table privileges per table were returned). The affected tables are:

- `emotional_memory`
- `gift_codes`
- `identity_model`
- `living_sessions`
- `memory_summaries`
- `proactive_notifications`
- `projects`
- `raw_conversation_archive`
- `reflection_insights`
- `relationship_economy`
- `relationship_memory`
- `sacred_moments`
- `session_emotional_arc`
- `session_journey`
- `subscriptions`
- `tasks`
- `user_devices`
- `user_explorer_passes`
- `user_goals`
- `user_knowledge`
- `user_knowledge_state`

With RLS enabled and no applicable policy, direct client row access is denied by RLS even though SQL table privileges exist. This is fail-closed at the row-policy layer, but the intent must be made explicit: either these tables are backend/service-role-only (then client grants should be reviewed and normally revoked), or a documented authenticated ownership policy is missing. Do not add blanket `TO authenticated` policies. Each policy needs an ownership predicate and operation-specific `USING` / `WITH CHECK` rules.

**No grant or policy changes were applied.** The finding is transferred as a mandatory access-model decision for the security stage; changing it without route-by-route ownership analysis could expose memory, identity, conversation, device, payment, or task data.

## 3. Existing owner-scoped policy patterns

The live catalog includes owner-scoped policies on tables including `profiles`, `working_memory`, `twin_internal_states`, `twin_personalities`, `user_fingerprints`, `user_consents`, `user_files`, `action_approvals`, `twin_task_runs`, and `twin_task_steps`. The observed expressions compare the row owner to `(select auth.uid())`; update policies observed for several tables include both `USING` and `WITH CHECK`.

Policy existence alone does not prove API authorization correctness. Backend routes must still derive the principal from the verified token and scope every read/write; client-supplied `user_id` is untrusted input.

## 4. Migration reconciliation

The repository tree contains 26 SQL migration files. The connected Supabase migration ledger contains 26 entries. Their ordered version/name inventory matches, including the three restored 2026-10-23 P0 migrations and the 23 later migrations through:

`20261219153826_harden_task_runtime_relations`

No migration was applied, replayed, squashed, or removed during this audit.

## 5. Runtime and integration mapping evidence

- The active Railway entrypoint is `backend/main.py`; it constructs the FastAPI application, adds CORS and governance middleware, configures rate limiting, and includes the central `api_router`.
- The central registry in `backend/app/api/routes/__init__.py` imports core routers and separately attempts optional routers. Optional imports can be skipped with a warning. A file existing in the repository is therefore not proof that its routes are mounted at runtime.
- The `living-world.tsx` screen uses `lib/httpClient` directly, alongside hooks, stores, service modules, local event buses, and device integrations. It is not fully represented by `src/services/twinApi.ts`.
- `src/services/twinApi.ts` and `authService.ts` pass `user_id` in some request bodies/query strings. Backend ownership enforcement must not trust that value as the authorization principal.
- Current frontend route inventory includes `index`, `genesis`, `living-world`, `session-restore`, `paywall`, and `forgot-password`, plus the Expo Router layout and not-found handling where present. Route-file presence and stack declaration are separate checks.

## 6. Verification status

The inspected HEAD has a successful Railway deployment status context. The GitHub Actions run associated with the same HEAD was still `in_progress` at audit time; no passing conclusion is claimed for that run.

This audit did not execute the app test suite, Android build, or live end-to-end user flows. Those results must be taken from completed CI/build runs, not inferred from static source or deployment status.

## 7. Phase 2 disposition

This document closes the **live schema and access-inventory portion** of Phase 2 with reproducible catalog counts and a concrete exception register.

It does **not** certify that all frontend capabilities have passed end-to-end integration tests or that all 21 zero-policy tables have a fully reviewed intended access model. Those are explicit follow-up items, not silently accepted gaps:

1. Map every screen action to its hook/store, HTTP method/path, mounted FastAPI route, feature/service, and exact DB tables/columns.
2. Resolve and verify the intended server-only versus authenticated-client access model for the 21 zero-policy tables.
3. Confirm every route scopes by the verified token principal; remove authorization reliance on caller-supplied `user_id`.
4. Capture completed CI and Android build evidence and attach it to the corresponding capability rows.

**No production schema, policy, grant, user record, or deployment was modified by this audit.**
