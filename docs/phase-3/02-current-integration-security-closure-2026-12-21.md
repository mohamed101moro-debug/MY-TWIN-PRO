# MyTwin Phase 3 — Current integration and security closure ledger

**Audit date:** 2026-12-21  
**Target:** GitHub `main`  
**Evidence head at authoring:** `0b3738b487f05c7694593033f6629fbebbe5b8de`  
**Status:** clean migration rebuild passed; account-worker local integration is being added to CI; whole-app and release security gates remain open.

## 1. Current inventory baseline

The current repository-level source matrix contains:

| Layer | Inventory | Meaning |
|---|---:|---|
| Expo Router screens | 8 | `_layout`, `index`, `genesis`, `session-restore`, `forgot-password`, `living-world`, `paywall`, `projects` |
| Living World capability surfaces | 9 | Study, Developer Lab, Business, Content Creator, Dreams, Life Coach, Task Manager, AI Image, Smart Home |
| Frontend service modules | 17 | Includes auth, Twin Eye, file, commerce, economy, referral, subscription and API facades |
| Public database tables | 47 | RLS enabled across the rebuilt schema |
| User-owned account tables | 45 | Canonical inventory in `backend/app/core/account_data_inventory.py` |
| Supabase migration files | 36 | Clean-install baseline plus incremental migrations |

These are inventory counts, not proof that every UI operation is reachable, authorized, persisted, and covered by a runtime test.

## 2. Database rebuild evidence

CI run **#975** on commit `62548d7c2f47d2a120e5289afc097ba8c2ba2acf` completed successfully.

- Backend: 279 passed, 21 warnings.
- Frontend typecheck and tests: passed.
- Android native module compile: passed.
- Full Supabase migration rebuild from an empty local database: passed.
- Migration ledger and rebuilt schema contract: passed.
- Account inventory verifier: passed against the rebuilt database.
- Living-session duration/statistics trigger smoke test: passed.

The migration-rebuild job applied all tracked migrations to a newly initialized local Supabase database and ran the account inventory verifier and trigger check against that rebuilt schema. This is not a claim that the clean-install baseline was applied to the existing production database.

## 3. Account lifecycle implementation and test boundary

### Implemented in source

- Owner-scoped account export over the 45-table inventory.
- Recursive redaction of credential-like fields and provider tokens.
- Deterministic bounded pagination and fail-closed export behavior.
- Private file export through temporary owner-scoped signed URLs.
- 30-day deletion grace period and restore endpoint.
- 30-minute deletion lease with compare-and-swap claim/renewal.
- Preflight of lifecycle columns, owner columns, file metadata and shared gift-code references.
- Storage namespace and bucket validation before object deletion.
- Dependency-aware deletion order, shared gift-code anonymization, Auth deletion, profile last.
- One-shot worker entry point; no application-startup invocation.

### Added test evidence

- Static contract tests cover inventory, export and worker structure.
- New behavioral tests cover live-lease exclusion, stale-lease claim, compare-and-swap renewal, lost-lease failure, storage path isolation, owner-scoped object removal, idempotent missing Auth user handling, and propagation of unexpected Auth errors.
- A disposable-local-Supabase integration harness now exercises export, redaction, signed file URLs, restore, real worker purge, storage removal, metadata removal, profile removal and Auth deletion. It explicitly refuses any URL except localhost/127.0.0.1.
- The integration harness is wired into the empty-database migration-rebuild CI job. Its result must be read from the first completed run containing that step; the earlier #975 run predates this integration harness.

### Operational boundary

No account deletion worker has been run against production. No production Cron/scheduler has been deployed. The new integration test is scoped to a disposable local Supabase stack in CI. Production worker activation remains blocked until the local integration passes and an explicit operational approval is recorded.

## 4. Screen → capability → service traceability

The existing `docs/phase-3/01-screen-capability-service-matrix.md` remains the source-level inventory. Its rows identify the eight screens, nine capabilities, hooks, stores, 17 services, endpoint families and known execution boundaries.

The following is the current closure status. “Source mapped” does not mean E2E verified.

| Screen / capability | Source mapping | Runtime/security evidence still required |
|---|---|---|
| Root layout and startup | Root providers, navigation and session restore identified | Physical-device lifecycle, route guard and crash recovery |
| Genesis/auth | AuthService and login/signup routes identified | Expired/invalid token, email-confirmation and account-state tests |
| Session restore | Restore API and pending-deletion path identified | Full token/restore race and expiry test |
| Password recovery | AuthService and recovery route identified | Provider delivery and rate-limit verification |
| Living World / chat | Shared HTTP client, TwinBrain, stores and capability components identified | One canonical conversation path; actual streaming remains unverified |
| Paywall | IAP bridge, billing and entitlement services identified | Google Play service account/package, real test-track purchase/restore/expiry |
| Projects | Owner-scoped CRUD API and project store identified | Two-user live HTTP/JWT isolation and visible screen call-site proof |
| Study | UI and `/api/study/*` route family identified | Persistence table/RPC, entitlement and failure-path E2E |
| Developer Lab | UI and `/api/code-lab/*` route family identified | Provider failure, output bounds, persistence and E2E |
| Business | UI and `/api/business/*` route family identified | Result persistence and per-user isolation |
| Content Creator | UI and `/api/creator/*` route family identified | Content bounds, provider failure and persistence |
| Dreams | UI and `/api/dreams/*` route family identified | Token-derived owner enforcement for user-ID path parameters |
| Life Coach | UI and `/api/life-coach/*` route family identified | Domain safety, input provenance and failure-path E2E |
| Task Manager | UI and `/api/pass/tasks/*` route family identified | Two-user CRUD, idempotency and offline/retry behavior |
| AI Image | UI and `/api/image-lab/*` route family identified | Upload bounds, storage ownership, consent and provider failure |
| Smart Home | UI and proposal/status routes identified | Physical-device executor and verified Home Assistant credential/consent path; current behavior is proposal-only |
| Twin Eye integration | Service and agent/consent route families identified | Prove no competing memory authority, consent revocation race, agent approval and owner isolation |

### Cross-cutting state and service ownership

The 17 service modules are enumerated in the Phase 3 matrix. The critical ownership boundaries are:

- AuthService owns authentication/session transitions and clears account-scoped frontend state on account changes.
- The shared HTTP client owns bearer-token transport and refresh-once behavior; automatic network retries must remain limited to idempotent methods.
- TwinEyeIntegrationService owns the Twin Eye API bridge and consent-scoped integration, not a second persistent memory store.
- FileStorageService owns file operations through authenticated backend endpoints; the server owns object paths and signed URL issuance.
- CommercePlugin / SubscriptionService / EconomyEngine coordinate purchase and entitlement projections; server verification remains authoritative.
- TwinBrain and the canonical backend memory pipeline own conversation/memory continuity. Capability UI state must not become a competing memory source.

A complete per-action table-to-column/RPC map and positive/negative authenticated test evidence are still required before Phase 3 can close.

## 5. Red-team and release blockers

| Finding | Severity / release impact | Current disposition |
|---|---|---|
| Main branch protection and required checks not enabled | High | Open; no branch protection mutation was made |
| Supabase leaked-password protection disabled on Free plan | Medium | Open; no plan upgrade or workaround |
| Google Play service account/package config and real purchase lifecycle not verified | Blocking paid release | Billing must remain fail-closed |
| RTDN requires configured OIDC and authoritative Play re-check; otherwise unavailable | Blocking paid release | Do not accept unsigned notifications |
| Smart Home physical-device executor not established | Feature limitation | Keep proposal-only; do not claim device control |
| Full authenticated HTTP/JWT E2E on current deployment not evidenced by this CI run | High | Needs dedicated test users and safe fixture |
| Application-level OpenTelemetry spans and actionable alert monitors not fully evidenced | Medium | Open observability work |
| Complete per-capability table/column/RPC and error-state mapping not yet closed | High | Continue route-by-route traceability |
| Production account worker/Cron not deployed | Intentional safety control | Remains disabled until isolated test and separate approval |

## 6. Exit criteria

Phase 3 and release security review may be marked complete only when:

1. The disposable-local-Supabase account integration test passes in CI.
2. Export/restore/delete and two-user isolation tests pass with independent synthetic identities.
3. Every screen action maps to a mounted route or documented local-only boundary.
4. Every protected route derives authority from the verified token, not caller-supplied IDs.
5. Each capability has success, failure, empty, offline and retry evidence where applicable.
6. Billing and Smart Home limitations are either completed or clearly excluded from the release scope.
7. Red-team findings are either fixed and re-tested or explicitly accepted as release exclusions with an owner and rationale.

Until these criteria are met, the correct status is **migration rebuild verified; account lifecycle and integration/security closure in progress; production release not certified**.
