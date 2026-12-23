# Production closure and Red Team baseline — 2026-12-20

Repository: `mohamed101moro-debug/MY-TWIN-PRO`  
Baseline branch: `main`  
Baseline commit: `c377f254177a1df2a16a7cac257b6341d09e1724`

## Verified deployment baseline

- GitHub default branch is `main`; repository connection has admin/push access.
- `main` points to `c377f254177a1df2a16a7cac257b6341d09e1724`.
- GitHub Actions run #665 for that exact commit completed successfully.
- Frontend typecheck/tests: success.
- Android prebuild and `:app:compileDebugKotlin`: success.
- Backend compile, tests and architecture gates: success.
- Backend test result: **209 passed, 12 skipped**.
- The 12 skipped tests are `test_tcma_all_layers.py` (10) and `test_tcma_integration.py` (2). CI log shows both `MYTWIN_TEST_SUPABASE_URL` and `MYTWIN_TEST_SUPABASE_SERVICE_KEY` are empty. Therefore no real Supabase integration suite ran.
- Railway production service deploys from this repository's `main`; latest deployment is `SUCCESS` for the same commit.
- Railway reports one production service, zero active issues, zero recent failures, and no staged changes.
- Railway public domain is `my-twin-pro-production.up.railway.app`.
- Tracing was enabled for the production service; config deployment `e19a8274-a2f5-4af7-8c08-66a087772589` completed `SUCCESS` on the same `main` commit.
- Live Railway verifiers passed: `/health` → 200 (900 ms) and `/ready` → 200 (433 ms), confirming liveness and a real Supabase service-role readiness round trip.
- A seven-panel observability dashboard is now configured: CPU, memory, HTTP p95 latency, HTTP 5xx rate, request rate, runtime error logs, and trace errors. No alert monitors are configured yet.
- Tracing coverage currently reports zero application-exported spans; edge tracing is enabled, but application-level OpenTelemetry instrumentation/coverage is not yet demonstrated.
- GitHub branch metadata reports `main` is **not protected** and has no required status checks.

## Current route and feature inventory

- Expo Router files: 8 (`_layout`, `index`, `genesis`, `living-world`, `session-restore`, `forgot-password`, `paywall`, `projects`).
- Hooks: 8.
- Zustand stores: 7 (direct source-tree count; older Phase 2 inventory's count of 8 is stale).
- Service modules: 17.
- Backend route modules/files: 56.
- The current route registry imports `goals`, `relationship`, `self_routes`, `twin_state_routes`, `projects`, `stt_routes`, and `tts_routes` as core imports. Earlier documentation describing several of these as optional is stale and must be refreshed.
- `twinApi.ts` currently calls `POST /api/memories/store` and the relationship endpoints `/state`, `/attachment`, `/journey`, and `/health`. The previous crosswalk's memory/relationship mismatch claims are stale.
- Living World imports nine capability surfaces: Study, Developer Lab, Business, Content Creator, Dream, Life Coach, Task Manager, AI Image, and Smart Home.
- The previous crosswalk still identifies a need to prove all route registrations and full screen → hook/store → service → HTTP → FastAPI → DB → authorization → test paths. The inventory is not yet a complete per-capability traceability matrix.

## Live Supabase observations

Project: `nckgqvpocawknhkruhip`  
Database status: `ACTIVE_HEALTHY`

- Live migration ledger contains **30** applied versions.
- Public schema contains **43** tables; RLS is enabled on all 43.
- Current catalog query returned **0** public RLS policies, **0** table grants to `anon`/`authenticated`, and **0** public function grants to those client roles.
- The zero-policy condition is consistent with the recent server-owned data-plane migrations and is fail-closed for direct client access because client table/function grants are absent. Do not add client policies or grants without a route-by-route ownership decision.
- A read-only function/view audit found 11 SECURITY DEFINER functions, zero without an explicit search_path, zero anon/authenticated EXECUTE grants, and zero public views lacking security_invoker.
- Supabase security advisor reports leaked-password protection disabled.
- Performance advisor reports two foreign keys without covering indexes and 60 unused indexes. Unused indexes are not automatically safe to delete; confirm workload and retention before changes.
- The current live catalog/migration snapshot differs from older Phase 2 documents that recorded 26 migrations and 36 policies. Older evidence must not be presented as current.

## Billing and external dependencies

- Google Play Billing native bridge and server-side verifier exist.
- Railway does not list `GOOGLE_SERVICE_ACCOUNT_JSON` or `ANDROID_PACKAGE_NAME`.
- The verifier returns no entitlement when the Google service account is unavailable; this is fail-closed.
- `POST /api/billing/rtdn` intentionally returns HTTP 501 until authenticated Pub/Sub OIDC verification and authoritative Play API re-checking are implemented.
- Do not simulate purchases, accept unsigned RTDN, or manually grant entitlements.
- Home Assistant is the selected Smart Home platform, but a real per-user instance/credential/consent path and physical device execution remain unverified.

## Red Team findings and closure gates

| ID | Finding | Severity | Required action |
|---|---|---|---|
| RT-01 | `main` branch protection and required checks are disabled | High | Enable protection/ruleset requiring CI and review before merge |
| RT-02 | 12 TCMA integration tests are skipped because CI Supabase test credentials are empty | High | Provision an isolated Supabase test project and add dedicated GitHub Actions secrets |
| RT-03 | No authenticated live HTTP/JWT smoke test has been executed | High | Create two dedicated E2E users and an owned fixture project; run the manual workflow added with this change |
| RT-04 | Leaked-password protection is disabled in Supabase Auth | Medium | Enable in Supabase Dashboard → Authentication → Settings → Password Security; verify sign-up/password update behavior |
| RT-05 | Google Play verifier configuration is absent | High for paid release | Configure service account and exact Android package in Railway; run Play test-track purchase/restore/replay/expiry tests |
| RT-06 | RTDN remains a deliberate 501 | Medium for paid release | Implement authenticated Pub/Sub OIDC push, idempotency, authoritative Play API lookup and delivery tests |
| RT-07 | Edge tracing is enabled, but no application-exported spans have been observed yet; alert monitors are also absent | Medium | Instrument/verify application spans and configure alert monitors if the Railway plan supports them |
| RT-08 | Two foreign keys lack covering indexes | Low/Medium | Review query plans and add indexes only where workload warrants |
| RT-09 | 60 indexes are currently unused per advisor | Informational | Do not drop automatically; assess production workload and observation window |
| RT-10 | Complete screen/capability traceability remains partial | High | Finish route-by-route mapping and run contract tests for every UI operation |
| RT-11 | Direct shell egress was unavailable; Railway verifiers now cover live health/readiness and anonymous-access rejection, but not authenticated tenant isolation | Blocking evidence gap | Run the committed manual live HTTP/JWT workflow from GitHub Actions with two dedicated E2E users |

## Live HTTP/JWT test harness

`scripts/verify_live_http_jwt.py` is read-only. It checks:
1. Anonymous and invalid bearer tokens are rejected.
2. Two dedicated users can access their own protected read routes.
3. User B cannot fetch User A's fixture project by ID.
4. User B's project listing does not include User A's project.

The manual workflow `.github/workflows/live-http-jwt.yml` requires:
- Repository variable `MYTWIN_E2E_API_URL` (HTTPS Railway API base URL).
- Secrets `MYTWIN_E2E_USER_A_JWT`, `MYTWIN_E2E_USER_B_JWT`.
- Secret `MYTWIN_E2E_USER_A_PROJECT_ID` referencing a disposable fixture owned by User A.

Use dedicated non-personal test accounts and synthetic data only. The script does not create, update, or delete production data and never prints bearer tokens.

## Explicit non-claims

This baseline does not certify:
- A successful authenticated HTTP/JWT test against the deployed API; current live verifiers prove only anonymous rejection and readiness.
- A real Google Play purchase, restore, renewal, acknowledgement or RTDN flow.
- A physical Home Assistant device operation.
- Full penetration-test coverage or a complete source-level audit of every module.
- Release readiness for paid production.

No production data, schema, RLS policy, client grant, secret value, or deployment configuration was changed in this audit.


---

## Follow-up execution record — 2026-12-20

This section supersedes the earlier point-in-time statements above where later execution changed the evidence.

### Current database and TCMA persistence
- Applied migration `20261220181617_tcma_memory_graph_and_person_nodes`; the repository migration filename matches the live Supabase ledger.
- Applied migration ledger: **31 versions**. Public schema: **47 tables**, with RLS enabled on all 47.
- Added server-owned tables `person_nodes`, `person_emotion_links`, `memory_graph_nodes`, and `memory_graph_edges`; added missing identity and relationship payload columns.
- The four new tables have RLS enabled, zero client policies, no `anon` or `authenticated` table grants, and explicit `service_role` access only.
- A synthetic SQL transaction exercised profile creation, person node, owner-bound person/emotion link, graph nodes and edge, identity model, and relationship snapshot. A cross-owner person/emotion link was rejected by the composite foreign key. Identical external graph memory IDs produced separate owner-scoped nodes.
- The transaction deleted both synthetic profiles; cascade cleanup was verified with **0 remaining rows** in profiles, person nodes, person/emotion links, graph nodes, graph edges, identity model, and relationship memory.
- Fixed service queries to scope person and graph lookups/updates by `user_id`; aligned relationship snapshots to the actual `stage` column.
- TCMA integration fixtures now use UUID-backed synthetic profiles, clean their rows, and explicitly refuse production Supabase credentials. Pure TCMA tests are no longer incorrectly classified as database integration tests.

### Authentication and tenant isolation
- Railway production two-user tenant-isolation verifier passed on deployment `e19a8274-a2f5-4af7-8c08-66a087772589`.
- User A created/read its synthetic project; user B received 404 when fetching it and did not see it in its own list. Both temporary Auth users, profiles, and the project fixture were deleted; SQL cleanup returned zero residual rows.
- Fixed auth dependency handling so profile HTTP 403 errors are not rewritten as 401.

### Billing and RTDN implementation
- Google Play verifier now exposes authoritative subscription state, including expired states for notification reconciliation; purchase verification still accepts only currently valid subscriptions.
- RTDN now verifies the Pub/Sub Google OIDC token, audience, verified service-account email, package, claimed token ownership, and then reconciles against the Play Developer API. It never grants entitlements from notification contents alone.
- RTDN remains unavailable with HTTP 503 until `GOOGLE_PUBSUB_OIDC_AUDIENCE`, `GOOGLE_PUBSUB_OIDC_EMAIL`, and the Google Play service account are configured. Unsigned pushes are rejected. Real Play Console purchase/renewal/RTDN tests remain pending developer-account setup.
- Android package `com.soulsync.mytwin` is configured in Railway without triggering a deployment.

### Observability and external settings
- OpenTelemetry service naming now prefers `OTEL_SERVICE_NAME`, then Railway's `RAILWAY_SERVICE_NAME`, matching the PR-attached application-span verifier.
- Application-span verification waits for PR #15 to merge and deploy; it has not yet been proven on production.
- Supabase Security Advisor still reports leaked-password protection disabled. The available Supabase connector cannot change Auth password-security settings; no unsafe database workaround was used.
- GitHub main branch protection / required status checks remain disabled; the connected GitHub API returned 403 for repository protection settings.
- No Railway alert monitor was created: existing dashboard items are RailQL query panels, incompatible with the monitor API's service/volume metric item requirement. No plan upgrade or paid resource was created.

### Release and test boundaries
- No production customer memory, project, profile, purchase, or entitlement data was changed by the TCMA schema smoke transaction; synthetic fixtures were removed.
- The schema change is additive and tracked in the live migration ledger and repository branch.
- The latest CI run for the current branch head is pending/in progress; only completed run results may be reported as passing.
- The PR remains unmerged; the production Railway deployment still runs the baseline `main` commit.
- No claim is made for physical-device testing, live Google Play purchases, live Pub/Sub delivery, or post-merge application spans.


---

## Follow-up execution record — 2026-12-22 (CI run #996)

This record supersedes the earlier pending local HTTP/JWT and account-worker statements where noted.

### Completed evidence on exact main commit
- Commit: `1f66b6b49a3d46f20233df30e084bb2c3b8376d5`.
- GitHub Actions run #996 completed with conclusion **success**; Android native compile, frontend typecheck/tests, backend/architecture gates, and full empty-database Supabase rebuild all passed.
- Backend suite: **290 passed, 21 warnings**.
- Empty-database rebuild: **37 migrations applied**; schema manifest verification passed for **47 public tables**, RLS, account lifecycle columns, and private Storage bucket.
- Local HTTP/JWT integration against disposable Supabase passed: real Supabase Auth JWTs, anonymous and invalid-token rejection, account restore, export redaction, deletion scheduling, project CRUD, request-body owner spoofing resistance, and cross-owner read/update/delete isolation.
- Local account worker test passed: export/restore lifecycle, owner isolation, cross-owner signed-URL and Storage-delete denial, and scoped purge. All fixtures are synthetic and disposable.
- Frontend and Android jobs passed on the same commit. This is CI evidence, not a production mobile-device QA certificate.

### Updated closure state
- Closed for this CI round: clean database rebuild + schema manifest; local account export/restore/deletion scheduling; local deletion worker/purge; two-owner project HTTP/JWT isolation; private file ownership checks.
- Still open: complete action-by-action E2E coverage for all 8 screens and 9 capability surfaces; live production authenticated E2E; production Cron deployment; any production account deletion; Google Play service-account and real purchase/RTDN delivery validation; application OpenTelemetry span verification; alert monitors; GitHub branch protection/required checks; Supabase leaked-password protection (not enabled on current free plan).
- No production account deletion, worker invocation, Cron deployment, paid resource, or production schema migration was performed in this CI round.
