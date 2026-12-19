# MyTwin whole-repository integration audit — baseline and blockers

**Audit date:** 2026-12-20  
**Authoritative source inspected:** GitHub `main`, HEAD `3c4ebe0ad33278f70e5ba4e61cacfc2494eab309`  
**Production Supabase project:** `nckgqvpocawknhkruhip`  
**Scope:** cross-layer source inspection, route registration, client contracts, live schema inventory, and supplied archive provenance.

> This is an audit baseline and exception register. It is not a certification that every file or capability is correct. No production application, database, policy, or user data was modified in this pass.

## 1. Source-of-truth and supplied archive

The supplied `MY-TWIN-PRO-main.zip` is not an authoritative mirror of the current GitHub tree:

- The archive has a flattened root layout (`app/`, `backend/`, `src/`, `store/`) while current `main` stores the application under `MY_TWIN_PRO/MY-TWIN-PRO/`.
- The archive contains 820 files and 53 backend route modules; current GitHub inventory is different and the current route directory has 56 route files.
- The archive has no `supabase/migrations` directory, whereas current `main` contains the 26 migration sources reconciled with the live ledger.
- The archive contains a root `.env` file. Its contents were deliberately not opened or copied into this report. Do not redistribute this archive. If it contains real credentials and was shared outside a trusted private channel, rotate those credentials and verify that none were committed to Git history. The repository `.gitignore` ignores `.env` and `.env.*`, but this does not sanitize an already-created archive.

All authoritative edits and release decisions must target the current nested project path on `main`, not the archive snapshot.

## 2. Confirmed frontend/backend contract defects or unresolved contracts

### P0/P1 — capability can call a route that is not present or not enabled

| ID | Frontend contract | Backend evidence | Consequence |
|---|---|---|---|
| INT-001 | `GET /api/self/absence_summary` from `app/living-world.tsx` | No matching handler in inspected `self_routes.py` | Request is expected to return 404 unless another mounted handler exists |
| INT-002 | `POST /api/chat/stream` from `src/services/twinApi.ts` | No `/stream` handler in inspected `chat.py`; `unified_chat` is in `ALWAYS_OFF_PROD` | Streaming client path is not supported by the production route policy as inspected |
| INT-003 | `POST /api/memories` from `src/services/twinApi.ts:storeMemory` | Memories router exposes `POST /api/memories/store` | Path mismatch; other code uses the correct `/store` contract |
| INT-004 | `GET /api/relationship` from `getRelationshipHealth` | Relationship router exposes `/state`, `/attachment`, `/health`, `/people`, `/journey` | Base path has no matching handler |
| INT-005 | `GET /api/relationship/insights` from `getRelationshipInsights` and `useRelationshipStore` | No matching handler in inspected relationship router | Capability has no confirmed backend contract |
| INT-006 | `GET /api/twin/state` used by `UnifiedBrainBridge` | `twin_state_routes` is optional in route registry | Must prove successful import and actual production registration |
| INT-007 | `GET /api/goals` from living-world | `goals` is optional in route registry | Must prove successful import and actual production registration |

These findings were established by source inspection. They have not yet been confirmed with request-level calls against the live production API.

### INT-008 — identity scoping

The backend `enforce_user_scope` dependency compares user IDs supplied in path/query/body to the authenticated token subject and rejects mismatches with 403. This is a useful fail-closed guard on routers where it is installed. It is not globally installed on every router, so route-by-route verification remains mandatory. The frontend should stop sending unnecessary `user_id` fields when the backend can derive the principal from the token; any retained user ID must be treated only as a consistency assertion, never as authority.

### INT-009 — optional router import behavior

The central router registry has optional imports that log and skip a router after import failure. This makes a green application startup insufficient proof that every advertised feature route is mounted. The production readiness endpoint currently checks Supabase/API configuration, not the full required-route inventory. Required feature routers need an explicit manifest and CI assertion against `app.routes` / OpenAPI.

## 3. Database access facts from live Supabase

The live catalog inspection previously recorded:

- 43 public base tables, 435 columns, 33 foreign keys.
- RLS enabled on all 43 public base tables.
- 36 public RLS policies.
- 21 RLS-enabled tables had no policies while `anon` and `authenticated` still had table grants.

This is fail-closed for direct row access where no policy applies, but the client grants should be reconciled to the intended model. Each affected table must be classified as backend/service-role-only or given narrowly scoped owner policies. Do not add blanket authenticated policies.

The local migration source inventory and live migration ledger were previously reconciled at 26/26. No migrations were executed during this audit.

## 4. Other architecture risks to trace

- Multiple frontend API abstractions coexist (`lib/httpClient`, `src/services/twinApi`, and feature/service bridges). Establish one canonical transport contract and audit all direct `fetch` calls, WebSocket/SSE paths, upload helpers, and service-specific clients.
- Many feature panels call the common chat endpoint with prompt prefixes rather than their dedicated feature endpoints. Confirm this is intentional product behavior; otherwise route the operation to its domain API and persist structured outputs.
- Several engine calls catch and suppress errors. Inventory every empty catch and silent fallback, then decide which failures are user-visible, retryable, auditable, or safely degradable.
- The app-level `/ready` endpoint does not prove all database tables, RLS rules, plugins, AI providers, or feature routers are ready.
- The production release router policy explicitly disables `unified_chat`; do not re-enable it without resolving duplicate chat route ownership and proving a single authoritative chat pipeline.

## 5. Required completion gates before claiming “no gaps”

1. **Repository inventory:** enumerate every tracked source/config/migration/test file on current `main`; classify runtime, test-only, generated, legacy, and documentation. Detect unreferenced files and import cycles.
2. **Frontend graph:** for every screen/component/action, trace imports → hooks/stores → service → HTTP method/path or local engine/event → backend contract.
3. **Backend graph:** enumerate every mounted route from the instantiated production app, not only source decorators. For each route trace dependencies, feature service/engine, database calls, tables/columns, transactions, and error behavior.
4. **Database graph:** map every table/column/FK/index/trigger/RPC/storage bucket to its owning feature, data lifecycle, RLS policy, grants, and server-side access path.
5. **Security:** cross-user IDOR tests, token expiry/refresh, RLS adversarial tests, RPC execute privileges, consent revocation races, upload/download ownership, rate limits, secrets and logs.
6. **Runtime proof:** run backend tests, frontend typecheck/tests/lint, import checks, route-contract tests, Android Gradle/Kotlin compile, and production smoke tests; retain exact commit and run URLs.
7. **Closure:** no unresolved route contract, unowned table, untested critical path, skipped required router, or silent error path may be marked complete.

## 6. Current disposition

**Whole-app integration certification: NOT YET PASSED.**

The audit has confirmed several cross-layer defects/unverified contracts and a sensitive archive-handling issue. The correct next action is to resolve these against current `main`, add automated contract and route-registration gates, then run the complete test/build/security matrix. No claim of “zero gaps” is justified until those gates pass.
