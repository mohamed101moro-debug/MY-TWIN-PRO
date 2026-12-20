# MyTwin whole-repository integration audit — baseline and blockers

**Audit date:** 2026-12-20  
**Authoritative source inspected:** GitHub `main`, HEAD `3c4ebe0ad33278f70e5ba4e61cacfc2494eab309`  
**Production Supabase project:** `nckgqvpocawknhkruhip`  
**Scope:** cross-layer source inspection, route registration, client contracts, live schema inventory, and supplied archive provenance.

> This is an audit baseline and exception register, not a certification that every file or capability is correct. The statement about no production database changes describes the initial baseline only; section 9 records a later non-destructive privilege-hardening migration.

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


## 7. Execution update — 2026-12-20

**Current source HEAD at update:** `4cad9b567488ad42ad047848500d206e44f2e524` on `main`.

The following implementation changes have been committed after the baseline above:

### 7.1 Contract and router fixes

- Removed the unsupported `GET /api/self/absence_summary` request from the living-world screen; it is not replaced with unrelated data.
- Replaced the nonexistent `POST /api/chat/stream` client call with the currently registered `POST /api/chat` contract. The existing callback interface now receives the completed reply as one chunk; this is not true server streaming.
- Corrected memory writes to `POST /api/memories/store`; the backend now validates content/importance, persists the supplied category into the existing `arabic_category` column, and returns 503 unless the insert is confirmed.
- Corrected relationship calls to use registered `/state`, `/attachment`, `/health`, and `/journey` endpoints. Relationship routes now derive the principal from the authenticated token rather than accepting a client-supplied user ID.
- Removed unsupported weekly-report and absence-summary requests instead of swallowing their 404 responses.
- Corrected capability-store endpoint names and request fields for business, study, life-coach, creator, task-manager, code-lab, stats, and recommendation operations.
- Corrected the recommendation response mapping to read both the success envelope (`data.recommendations`) and fallback envelope (`recommendations`).
- Promoted routers used by core screens/capability calls to required imports: goals, relationship, self, twin state, awareness, projects, stats, recommendations, vision, STT, and TTS. Added route-registry assertions for their frontend-facing contracts.
- Fixed the preventive scheduler's database accessor to use the repository's actual service-role accessor (`get_db`).

### 7.2 Project persistence and ownership

- The previous projects router imported a nonexistent `get_supabase_client` accessor and had no POST or PUT endpoint; its single-project read/delete paths were not owner-scoped.
- Replaced it with authenticated owner-scoped GET/POST/PUT/DELETE operations. Every read/update/delete filters by both project ID and the authenticated user ID; create derives `user_id` from the token.
- Connected `useProjectStore` to those API contracts. Create/update/delete now report failure instead of claiming success after a swallowed request error. State/progress/AI context are persisted inside the existing JSONB `data` column under a reserved metadata key.
- Live schema inspection confirmed the `projects` table already has `id` UUID, `user_id`, `type`, `title`, `preview`, `data` JSONB, `tags` text array, `pinned`, `created_at`, and `updated_at`; no migration was needed.
- Added project-route ownership tests. The projects store still has no confirmed screen/component call site in the current frontend tree; persistence is wired, but visible UI integration remains open.

### 7.3 Transport reliability

- Changed the shared HTTP client so automatic network/timeout retries are limited to idempotent GET/HEAD/OPTIONS requests. POST/PUT/DELETE are not replayed after ambiguous network failures, preventing duplicate writes, task creation, memory inserts, and other side effects.
- A single 401 refresh-and-retry remains allowed because the original request was rejected as unauthenticated.
- Added tests for no automatic replay of POST, PUT, and DELETE requests.

### 7.4 Database reconciliation

- Rechecked the live Supabase migration ledger against the current `main` migration source directory: **26 local SQL migrations and 26 live ledger entries**. No migration was pushed or replayed.
- Confirmed that `emotional_memory.arabic_category` exists in the live schema, so the category persistence fix requires no schema change.
- No RLS policy, table grant, production row, or user data was modified. The previously recorded 21 RLS-enabled tables with no policies and client grants remain an open access-model review; they were not changed blindly.

### 7.5 Verification evidence and limits

- On commit `4875734a76dca68d8a6a2946b0892db92eae0ac1`, GitHub Actions reported **Backend compile/tests/architecture gates: success** and **Frontend typecheck/tests: success**. The Android native compile job was cancelled by subsequent pushes before its Gradle compile step completed.
- Later pushes repeatedly cancelled earlier CI runs. The latest run for `4cad9b567488ad42ad047848500d206e44f2e524` was still pending at the time of this update; it has not supplied final results for the complete change set.
- Railway reported a successful deployment status for earlier commit `c30dc4c65a1817714e6396e8c3103ce63c39b365`. The latest source commit does not yet have a successful deployment status recorded. Direct Railway log/deployment inspection was unavailable because the connected Railway identity did not have viewer access.
- Production HTTP smoke tests and latest-commit Android Gradle/Kotlin compilation remain unverified.

## 8. Remaining blockers — do not mark integration complete

1. Run the complete CI matrix on one stable latest commit: backend suite, frontend typecheck/tests, and Android `:app:compileDebugKotlin`. The recent sequence of pushes caused cancellation before the final matrix completed.
2. Confirm the latest Railway deployment and run authenticated production smoke tests for chat, memory store/read, relationship, goals, projects CRUD, STT consent denial/allow, TTS, task manager, billing status, and Twin Eye approvals.
3. Finish the frontend usage graph. `useProjectStore` currently has no confirmed screen/component caller. `useCapabilityStore` is exposed through the composite store but its capability actions have no confirmed screen callers; current feature panels primarily use `UnifiedBrainBridge`. Decide whether to connect these stores to UI or retire them as unused code.
4. Audit all remaining API response envelopes, direct fetch/WebSocket/SSE clients, silent catches, and service-to-table mappings. The route fixes in this update do not constitute a full-file audit.
5. Complete the RLS/grants ownership matrix for the 21 tables with no policies. Preserve server-only access where intended; add narrowly scoped client policies only where direct client access is a deliberate requirement.
6. Review the preventive scheduler beyond its database accessor: its current query selects up to 50 profile IDs without a verified recent-activity predicate and passes placeholder mood/energy values. It is not yet evidence of a production-grade personalized proactive loop.
7. Inspect the supplied ZIP's root `.env` provenance outside this source audit. If it contained real credentials and left a trusted private channel, rotate them and inspect Git history; the file contents were not opened.

**Current disposition: PARTIAL IMPLEMENTATION — INTEGRATION CERTIFICATION NOT PASSED.** No zero-gap or production-complete claim is made.


## 9. Follow-up implementation and live security hardening — 2026-12-20

### 9.1 Current implementation commits

- Security entitlement source fix: JWT `user_metadata.tier` and top-level `tier` are no longer accepted by `extract_tier`; only server-managed `app_metadata.tier` is informational. Governance middleware resolves the effective entitlement using `get_user_tier(user_id)` and fails closed to `free` if that lookup fails.
- Capability authorization now uses the effective tier passed from the authenticated backend dependency. It no longer substitutes a cached or direct `profiles.tier` value when checking a protected capability. A database failure denies the protected capability.
- Chat requests now have a constrained `requested_capability` allowlist. If the backend rejects that capability, it returns a denial envelope without running the model for that specialist request.
- `useTwinBrain` sends the resolver's capability intent to the backend. The matching panel opens only when the backend does not return `capability_denied`.
- All nine capability panels are mounted in the living-world chat surface. Business, developer lab, dreams, life coach, smart home, study, creator, image lab and task manager actions now call their corresponding authenticated backend endpoints rather than simulating success with a generic chat reply.
- The Life Coach panel deliberately routes nutrition/fitness/sleep/financial prompts through the context-aware coaching session while it does not collect verified biometrics or financial figures. It does not submit fabricated body measurements or financial balances.
- The Image Lab now supports image selection through the installed Expo Image Picker. Analyze/edit actions send the selected image bytes; generate/enhance use the dedicated image-lab routes.
- Projects now have a navigable screen and owner-scoped CRUD. Persisted project cache is tagged with its owner and cleared on account change before it can be displayed.
- Task Manager now reads and writes the durable `public.tasks` store through the authenticated PASS endpoints, including complete and reopen. It no longer represents an unpersisted chat memory as a saved task.
- Added regression tests for tier escalation, fail-closed entitlement lookup, task ownership, task persistence failure, and route registration.

### 9.2 Supabase production privilege hardening

Live inspection of project `nckgqvpocawknhkruhip` found 27 RLS-enabled tables with zero policies. Of these, 21 tables still had direct `anon` and `authenticated` table grants. The frontend source tree had no direct `supabase.from(...)` data access, and these tables are used through the FastAPI backend's service-role database client.

Applied production migration:

- Version: `20261220003404`
- Name: `revoke_client_grants_server_owned_tables`
- Action: `REVOKE ALL PRIVILEGES` from `anon` and `authenticated` on the 21 server-owned tables listed in the migration source.
- Preserved: RLS state, all data, all policies, and `service_role` SELECT/INSERT/UPDATE/DELETE privileges.
- Post-apply read-only verification: all 21 tables still have RLS enabled, zero client grants, and service-role SELECT/INSERT/UPDATE/DELETE privileges.
- The remaining six zero-policy tables already had service-role-only grants before this migration.
- No policy was added to memory, subscription, identity, task, device or project tables. No production data was deleted or modified.

The source migration is stored at:
`MY_TWIN_PRO/MY-TWIN-PRO/supabase/migrations/20261220003404_revoke_client_grants_server_owned_tables.sql`.

Live migration ledger now contains 27 entries, including version `20261220003404`.

### 9.3 Latest verification status and remaining release gates

- Commit `4b1803466ba2a280674a4220bdba1c414e248cc9`: Frontend typecheck/Jest and backend compile/full tests/architecture gates passed. GitHub recorded a successful Railway deployment status for this commit. Its Android compile was cancelled by a later push before completion.
- Commit `5c318f4388255d9e14ac7faf51838409c5a54492`: specialist panel API wiring was committed; its CI run was superseded by the next push.
- Current code HEAD at this addendum: `971b7159485ff91b06aafe13e1297e5199f9d41e`. Its CI run is in progress; final Backend, Frontend and Android results are not yet available.
- The earlier baseline commit `cac61a7997b52ef5bbf8b35f81682a37042568bf` passed the complete matrix including `:app:compileDebugKotlin`. That does not certify the later capability/security changes.
- Railway's latest confirmed success is still commit `4b18034`; Railway deployment/log viewer access is unavailable to this connection, and no authenticated production smoke suite has been run for the later commits.
- Supabase security issues at warning severity now show one remaining finding: leaked-password protection is disabled. The available Supabase tools do not expose the Auth password-security setting; enable it in Supabase Dashboard → Authentication → Settings → Password Security.
- RLS/no-policy informational findings remain by design for server-owned tables. Their client table grants have now been revoked. They should not be “fixed” by adding broad user policies.
- Remaining implementation review: verify every API response envelope and error state under real authenticated sessions; review all remaining direct SQL access for owner predicates; validate consent-denial/approval flows for camera, microphone, location and smart-home actions; and verify the proactive scheduler's user-selection and state inputs.
- Production release gate remains open until the latest commit has a fully successful CI matrix including Android Gradle/Kotlin, is deployed successfully, and passes authenticated production smoke tests.

**Disposition:** meaningful cross-layer integration and production privilege hardening have been implemented, but full integration certification is still **NOT PASSED**.


## 9.4 Full public-schema data-plane lockdown — 2026-12-20

A further catalog audit found that some tables with permissive self-row policies still granted direct client UPDATE, including `profiles`; the profile update policy did not restrict sensitive columns such as `tier`. The application repository contains no direct Supabase JS data, realtime, or storage access; the mobile app uses authenticated FastAPI endpoints, and backend database access uses the service-role client.

Applied migrations:

- `20261220004024_revoke_public_client_data_plane_privileges`
- `20261220004053_revoke_public_client_data_plane_privileges`

These migrations revoke client privileges across all existing `public` tables/views, sequences, and functions, including `PUBLIC`, `anon`, and `authenticated`. They also remove the default client grants for future `postgres`-owned app migrations. Existing RLS policies remain unchanged as defense-in-depth.

Post-apply catalog verification:
- 43 public table/view objects inspected; **0** objects grant anon/authenticated SELECT, INSERT, UPDATE, or DELETE.
- **0** public sequences grant anon/authenticated USAGE/SELECT/UPDATE.
- **0** public functions grant anon/authenticated EXECUTE, including PUBLIC-inherited execution.
- Service role retains CRUD on all 43 public table objects and EXECUTE on all 13 public functions.
- The `postgres` default ACL for public tables, sequences and functions no longer grants PUBLIC/anon/authenticated.
- The permissive `profiles_self_update` policy remains present but is not reachable through PostgREST by client roles because the corresponding table privileges are revoked.
- Live migration ledger and repository migration source must now reconcile at **29/29** after the three applied security migrations are committed locally.

A further attempt to alter the platform-managed `supabase_admin` default ACL was rejected by PostgreSQL with permission denied and was not applied. Current objects are locked down; future objects created under that platform role may inherit its platform default client grants and should be checked after any Supabase-managed schema change.

### 9.5 Production API boundary hardening

- Public `/health` now returns only a minimal liveness response; detailed kernel state is no longer exposed there.
- `/admin/kernel` now requires the existing admin-key dependency.
- `/api/system/status` now requires an authenticated active user and filters heartbeat reads by that user ID. Raw database exception text is no longer returned.
- `/ready` now performs a read-only Supabase service-role round trip against `profiles.id` and returns HTTP 503 when the database is unreachable; it does not return profile data.
- Added tests for admin route protection, authenticated system status, per-user heartbeat scoping, and readiness fail-closed behavior.

### 9.6 Latest evidence

- Full CI matrix on commit `b1c3b2b6de412907c0d422a7293dc22e266e1a2a`: **success**, including Backend, Frontend, Expo Android Prebuild and `:app:compileDebugKotlin`.
- Railway deployment `e1a6039a-4a1e-4713-86ef-59672683c6b6` for that commit: **SUCCESS**.
- Production HTTP verifier results on that deployment: `GET /health` = 200; `GET /ready` = 200. Runtime logs show service-role client creation, Supabase REST 200 responses, all nine feature plugins initialized, Brain Scheduler and Proactive Awareness started, and no `Traceback` matches in the inspected window.
- These runtime checks precede the new readiness/admin/system-status hardening and the last two database migrations. They must be reverified after the next deployment.
- The latest CI/deployment after this addendum is still pending; no claim is made that the newest commit is production-certified.


## 9.7 Final integration hardening follow-up

- Removed the unused legacy `useCapabilityStore` from the global twin-store facade and deleted the unconsumed store file. Its specialist actions had no UI call sites; the nine mounted panels now use their dedicated API contracts.
- Project cache operations now capture the owner ID before asynchronous requests and ignore late fetch/create/update/delete responses after an account switch. Regression tests cover these races.
- Expanded the API route-registry contract to include every route invoked by the nine capability panels.
- Smart Home is explicitly proposal-only until a real device adapter is registered with the Execution Gateway and user approval flow. The backend no longer reports an AI recommendation as an executed device action; the UI labels it as a proposal and no longer awards execution points.
- Removed the remaining Pydantic v1 field introspection in tests.
- The Smart Home device-control integration remains a functional product gap: no registered hardware executor exists in the current tool registry. No physical device action is claimed or attempted.


## 9.8 Final server-only RLS posture — 2026-12-20

Applied migration `20261220005804_drop_public_client_policies_server_only` after verifying that every remaining public-schema policy targeted only `authenticated` and that the backend has a single service-role Supabase client (no user-scoped/anon Supabase client).

The migration drops every policy in schema `public` while keeping RLS enabled on all existing tables. This is intentional: all application data access is through authenticated FastAPI routes; the backend service-role client bypasses RLS. Removing the old self-service policies also eliminates latent paths such as unrestricted self-row updates on `profiles` if a client grant is accidentally reintroduced.

Post-migration live catalog verification:
- **43/43** public base tables have RLS enabled.
- **0** public RLS policies remain.
- **0** public tables grant anon/authenticated CRUD.
- **0** public sequences grant anon/authenticated privileges.
- **0** public functions grant anon/authenticated execution.
- **43/43** tables retain service-role CRUD.
- Live migration ledger is now **30 entries**. The migration source file is included in this commit to restore **30/30** repository parity.

Supabase security warning inventory now contains one warning: leaked-password protection is disabled. Enable it in Supabase Dashboard → Authentication → Settings → Password Security. A prior attempt to alter platform-managed `supabase_admin` default privileges was rejected by PostgreSQL permissions and was not applied; app migrations executed as `postgres` have restricted default grants. Continue auditing any future Supabase-managed public-schema objects.


## 9.9 Proactive notifications — consent, delivery and scheduler reliability

The previous preventive scheduler passed placeholder mood/energy values, awaited a synchronous coach method, and did not require explicit opt-in. The app registered Expo tokens in `user_devices`, while the proactive sender expected OneSignal external-user delivery; these paths were disconnected.

Implemented:
- A canonical Expo token registration helper now stores the token in `profiles.push_token` and `user_devices`, used by awareness, push and economy token routes.
- Notification settings now have separate `enabled` and `proactive_enabled` flags. Both default to **false**; partial updates merge without resetting other preferences.
- The settings screen loads and saves server-side preferences and exposes a separate proactive check-in consent switch. Proactive opt-in requires general notifications and a registered device.
- The scheduler considers only onboarded, non-deleted profiles active within seven days, with a registered Expo token and both explicit opt-ins.
- It reads fresh `twin_internal_states` data (maximum 48 hours old), converts normalized energy to the coach's 0–100 scale, maps only known negative mood labels, and skips stale/unknown state rather than inventing values.
- Corrected the synchronous `PreventiveCoach.check_and_intervene` call; it is no longer awaited.
- Proactive messages now use the Expo push token registered by the mobile app. Delivery success requires an accepted Expo ticket, not merely HTTP 200.
- Successful messages are recorded in `proactive_notifications`; preventive check-ins have a 24-hour per-user cooldown.
- The sender rechecks consent at send time, so background work and direct API calls cannot bypass opt-out.
- `backend/main.py` now starts the preventive scheduler as a managed background task during API lifespan and cancels it cleanly during shutdown; a regression test prevents the scheduler from becoming an unmounted orphan again.
