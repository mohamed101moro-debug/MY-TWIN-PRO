# Phase 2 — API and Backend Contract Map

**Repository:** `mohamed101moro-debug/MY-TWIN-PRO`  
**Branch:** `main`  
**Evidence snapshot:** 2026-12-19  
**Status:** evidence-backed partial map; not a phase-closure claim.

## 1. Runtime authority

- The active Railway ASGI entrypoint is `backend/main.py` (its module docstring explicitly identifies it as the active runtime entrypoint and the Docker command as `uvicorn main:app`).
- The entrypoint imports `api_router` from `app.api.routes` and mounts it once with `app.include_router(api_router)`.
- Middleware visible in the entrypoint includes CORS, `GovernanceMiddleware`, configured rate limiting, slow-request logging, a global exception handler, and a chat semantic-interpretation middleware.
- Health/readiness routes are declared directly in `backend/main.py`: `/`, `/health`, `/ready`, `/admin/kernel`, and a hidden-schema compatibility `/api/health`.

## 2. Router registration model

`backend/app/api/routes/__init__.py` uses `_include_router_once` to avoid registering the same router object more than once.

### Explicitly imported and registered

`auth`, `chat`, `memories`, `profile`, `study_routes`, `code_lab_routes`, `business_routes`, `creator_routes`, `dream_routes`, `life_coach_routes`, `image_lab_routes`, `smart_home_routes`, `task_manager_routes`, `economy_routes`, `ads`, `billing`, `billing_routes`, `referral`, `push`, `perception_snapshot`, `system_routes`, `challenge_routes`, `twin_eye_ai`, `agent_approvals`, `consent_routes`, `agent_task_runs`.

### Optional import registry

The registry attempts optional modules such as `goals`, `passport_routes`, `awareness_routes`, `consciousness_routes`, `onboarding`, `account`, `avatar_routes`, `sync_routes`, `projects`, `stt_routes`, `tts`, `recommendations`, `stats`, `relationship_economy_routes`, and `twin_state_routes`. An import failure is logged and skipped. Therefore, file existence is not proof that an endpoint is mounted in a running deployment.

A second import group attempts `vision_routes`, `ritual_routes`, `self_routes`, `tts_routes`, and `files`. Failures for `ritual_routes` or `files` are fatal during router import; other failures are warnings.

## 3. Frontend-to-backend capability map

| UI / entry point | Frontend call observed | Backend contract found | Identity / authorization evidence | Mapping status |
|---|---|---|---|---|
| Living World — conversation | `POST /api/chat` via shared HTTP client path | `chat.py`, router prefix `/api`, `POST /chat` | `get_current_user_id`, tier dependency, daily cap and capability gate; unified brain receives user ID | Direct match |
| Living World — memory wing | `GET /api/memories?user_id=...` | `memories.py`, prefix `/api/memories`, `GET /` and additional memory read endpoints | Route uses `get_current_user_id`; do not treat caller-supplied query user_id as authorization | Path match; query contract needs client cleanup/verification |
| Living World — goals wing | `GET /api/goals?user_id=...` | `goals.py` exists and is attempted as optional router | Actual mount depends on import success; handler-level auth not yet audited | Conditional / unresolved |
| Living World — dreams wing | `GET /api/dreams/history/{userId}` | `dream_routes.py` is explicitly registered | Handler-level ownership contract not yet audited in this pass | Route module registered; exact operation pending |
| Living World — files wing | `GET /api/files?limit=30&offset=0` | `files.py`, prefix `/api/files`, list, upload, signed download, delete | Every listed operation uses `get_current_user_id`; storage methods receive authenticated user ID | Direct match |
| Living World — file open/delete/upload | FileStorageService operations | `POST /api/files`, `GET /api/files/{file_id}/download`, `DELETE /api/files/{file_id}` | Authenticated user ID is passed into storage layer | Contract family match; inspect service payload/error mapping in capability pass |
| Living World — system status | `GET /api/system/status` | `system_routes.py`, prefix `/api/system`, `GET /status` | Status handler exists; complete response ownership/privacy review pending | Direct path match |
| Living World — device perception | `POST /api/perception/snapshot` | `perception_snapshot` explicitly registered | UI filters snapshot fields by active consent scopes before sending | Path match; consent enforcement must also be verified server-side |
| Living World — energy refresh | `GET /api/economy/energy/status` | `economy_routes.py`, prefix `/api/economy`, `GET /energy/status` | Authenticated user ID and tier dependency | Direct match |
| Living World — push token | `POST /api/economy/push-token` | `economy_routes.py`, matching operation | Auth dependency observed | Direct match |
| Auth service — login/signup | `POST /api/auth/login`, `POST /api/auth/signup` | `auth.py` explicitly registered | Token persistence and account-state hydration in AuthService | Module match; exact request/response tests required |
| Auth service — forgot password | `POST /api/auth/forgot-password` | `auth.py` explicitly registered | Auth entry point excluded from automatic refresh replay in HTTP client | Module match |
| Auth service — restore | `GET /api/auth/verify-token?user_id=...` | `auth.py` explicitly registered | Client preserves local session on transient 5xx/network/429; explicit rejection clears session | Module match; verify token endpoint ownership binding |
| Profile | Profile API module | `profile.py`, prefix `/api/profile`, GET/PUT root and mood endpoints | `get_current_user_id`; DB update filters profile by authenticated ID | Backend contract verified; frontend caller map pending |
| Twin Eye AI | Integration service exists | `twin_eye_ai.py`, prefix `/api/twin-eye`, catalog, context, memory events, AI execute | Authenticated user and tier dependencies | Backend contract verified; complete frontend call map pending |
| Agent approvals | Approval UI/service not exhaustively traced | `agent_approvals.py`, prefix `/api/agent/approvals`, list/approve/deny | Authenticated owner passed to approval service; tier on approve | Backend contract verified |
| Persistent agent runs | Task-run UI/service not exhaustively traced | `agent_task_runs.py`, prefix `/api/agent/runs`, create/read/advance/cancel | Authenticated owner passed to runtime; tier on advance | Backend contract verified |
| Consent | Twin Eye integration reads active consents | `consent_routes.py`, prefix `/api/consent`, GET/POST root | Authenticated user ID passed to consent service | Backend contract verified |

## 4. Client transport and state boundaries

- `lib/httpClient.ts` is the shared HTTP transport observed in the main screen and services. It attaches a bearer token when available and retries an authenticated request once after a 401 through the refresh endpoint, while excluding login/signup/refresh/forgot-password entry points from replay.
- `src/services/twinApi.ts` is a separate service facade for chat, streaming, twin state, memories, and relationship calls. It is not the sole API boundary: `app/living-world.tsx` also calls `apiGet` and `apiPost` directly.
- `AuthService` persists tokens and user ID, hydrates account-scoped stores, and resets account state on logout or account change.
- The screen uses `useTwinBrain`, `useVoicePresence`, `useTwinStore`, StateBus, PresenceBridge, EventBus, device presence and Twin Eye integration. These are separate state/event channels and must be mapped in the later state-authority pass before claiming a single source of truth.

## 5. Confirmed contract risks / follow-up items

1. **Caller-supplied user IDs in read URLs:** the screen appends `user_id` to memory/goals URLs and AuthService appends it to verify-token. The inspected memory/profile handlers use authenticated identity dependencies. The server must remain authoritative and must never trust a query user ID for ownership. Remove unnecessary client parameters where contracts allow and add cross-user negative tests.
2. **Optional router ambiguity:** goals, twin-state and other optional modules may exist but be skipped at runtime. Validate the actual deployed `app.routes`/OpenAPI inventory and fail CI for required router import failures.
3. **Multiple client abstractions:** direct `apiGet/apiPost` use and `twinApi.ts` coexist. Document the canonical client and prevent divergent auth, timeout, serialization and retry behavior.
4. **Streaming contract:** `twinApi.ts` calls `POST /api/chat/stream`; the full route decorator/response contract and client streaming implementation still require direct contract verification.
5. **Twin-state contract:** `twinApi.ts` calls `/api/twin/state`; the router is optional in the registry. Runtime registration and endpoint contract must be proven.
6. **Consent boundary:** the screen filters outgoing sensor fields by local active-consent scopes. Server-side consent checks, expiry semantics, revocation races and audit behavior must independently enforce the same scopes.
7. **Production readiness:** `/ready` currently checks Supabase configuration and HTTPS API URL configuration; it does not prove every optional plugin/router is healthy.

## 6. Evidence and closure criteria

This document is based on the `main` source tree and direct source reads of the runtime entrypoint, router registry, primary frontend screen, shared HTTP client, auth/twin API services, and selected backend route modules.

This is **not yet a complete Phase 2 closure**. Remaining evidence required:
- Extract every frontend HTTP operation and map all route decorators, including optional routers.
- Verify the live deployed route table against source registration.
- Map each feature's service, store, hook, backend module, database objects and tests.
- Verify server-side authorization and data ownership for every operation.
- Complete database table/column/FK/RLS/GRANT/RPC mapping and test references.
- Record actual test run/CI evidence for the mapping checks.


## 7. Phase 3 closure addendum — 2026-12-20

This document records the earlier source snapshot. The following contracts were verified or corrected on `phase-3-production-hardening`:

- `POST /api/chat/stream` is now a registered SSE endpoint. It uses the canonical UnifiedTwinBrain pipeline and emits token events before the final response envelope. Buffered and streaming chat no longer use competing identity/memory paths.
- The mobile streaming client parses `text/event-stream`, token events, final envelope, cancellation and error events.
- The memory write contract is `POST /api/memories/store`; the unsupported root memory POST is not used.
- The Living World screen no longer requests the unmatched `/api/self/absence_summary` endpoint.
- Relationship service calls use the registered state, attachment, health and journey endpoints.
- Nine specialist capability plugins are required during startup. Capability readiness and required route-prefix readiness are included in `/ready`; a failed/missing capability or route prevents readiness.
- Approval status now has an owner-scoped `GET /api/agent/approvals/{approval_id}` endpoint that omits the stored payload, payload hash and idempotency key.
- Smart Home exposes owner-bound Home Assistant device discovery and an approval-gated device-action route. The adapter requires HTTPS, an explicit owner ID and a non-empty entity allowlist; the backend verifies the resulting device state.

The latest observed backend run reported 270 passed and 13 skipped, with compilation and architecture gates passing. Frontend typecheck/tests passed. Android compilation was still running at the last check. The 13 skips include the opt-in live JWT HTTP test because its dedicated user-token secrets were not configured.

The live production deployment still runs the `main` branch. This PR's branch changes have not been deployed; post-deploy route inventory and smoke tests remain a release gate.
