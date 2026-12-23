# Phase 2 — Screen, State and Capability Inventory

**Snapshot:** 2026-12-19 · **Branch:** `main` · **Status:** inventory baseline, not closure.

## 1. Route-level screen inventory

The Expo Router tree contains these seven files:

| Route file | Initial mapping / purpose | Status |
|---|---|---|
| `app/_layout.tsx` | Root navigation and providers | Needs complete provider/guard audit |
| `app/index.tsx` | Main entry/auth routing | Needs screen-to-service trace |
| `app/genesis.tsx` | Genesis/onboarding surface | Needs route reachability and backend trace |
| `app/living-world.tsx` | Main continuous companion experience | Partially mapped in `02-api-backend-contract-map.md` |
| `app/session-restore.tsx` | Session recovery | AuthService restore contract identified |
| `app/forgot-password.tsx` | Password recovery | AuthService forgot-password contract identified |
| `app/paywall.tsx` | Subscription / entitlement UI | Needs full billing and purchase verification |

The file `app/paywall.tsx` exists in the file-based route tree. Its absence from a hand-authored Stack list alone is not proof that it is unreachable; route registration and navigation call sites must be verified.

## 2. Frontend state inventory

The repository tree contains eight hooks:

- `useBondLevel`
- `useBreathAnimation`
- `useDeviceContext`
- `useEmotionalState`
- `useEntityState`
- `usePresence`
- `useTwinBrain`
- `useVoicePresence`

The repository tree contains eight Zustand stores:

- `useAwarenessStore`
- `useCapabilityStore`
- `useConversationStore`
- `useCreditsStore`
- `useProjectStore`
- `useRelationshipStore`
- `useTwinCoreStore`
- `useTwinStore`

The repository tree contains 17 files under `src/services/`, including AuthService, TwinEyeIntegrationService, FileStorageService, EconomyEngine, SubscriptionService, CapabilityGate, PluginClient and the twinApi facade.

These counts are file inventory only. They do not prove every hook/store/service is used, connected, or covered by tests.

## 3. Living World observed capability surfaces

The main screen contains seven visible wing categories:

| Wing | Observed source / action | Backend or data boundary | Status |
|---|---|---|---|
| Memory | `GET /api/memories` | Memory route + authenticated user context | Route matched; complete schema mapping pending |
| Perception | DevicePresenceEngine sensor snapshot | Consent-filtered `POST /api/perception/snapshot` | Client consent filter observed; server enforcement pending |
| Emotion | StateBus values | Local state projection | Need map to canonical backend identity/emotional state |
| Intuition | Local explanatory placeholder in inspected handler | No authoritative API operation established | Must not represent as complete capability without evidence |
| Goals | `GET /api/goals` | Optional `goals` router | Runtime mount and handler security unresolved |
| Dreams | `GET /api/dreams/history/{userId}` | Explicitly registered `dream_routes` | Endpoint path matched at module level; ownership/schema tests pending |
| Files | `GET /api/files` plus upload/download/delete service | Authenticated private file API | Route family and owner scoping observed |

Other observed Living World operations include chat, economy overview, energy status, push-token registration, system status, periodic perception snapshots, local chat history persistence, and voice/presence integrations.

## 4. Architecture traceability requirements

For every screen and every capability, the final matrix must include:

`screen/route → component → hook → store → service/client → HTTP method/path → mounted FastAPI route → auth dependency → feature/service → tables/columns/RPC/storage → RLS/GRANT → tests`

Use explicit states:
- **Verified:** source or runtime evidence directly proves the link.
- **Partial:** one or more links are inferred or not yet inspected.
- **Unresolved:** file exists but reachability, registration, authorization or runtime behavior is unproven.
- **Not applicable:** no backend persistence or network boundary is intended.

## 5. Phase 2 evidence ledger

| Area | Current evidence | Remaining work |
|---|---|---|
| Repository inventory | 7 app route files, 8 hooks, 8 stores, 17 service files, 56 route Python files | Trace all call sites and unused/orphan modules |
| Runtime entrypoint | `backend/main.py` mounts central `api_router` | Capture deployed route inventory and plugin health |
| Router registry | Explicit and optional registration paths documented | Prove all required optional imports and duplicate-free operation at runtime |
| Frontend API | Main screen, HTTP client, AuthService and twinApi inspected | Extract every HTTP call across all TS/TSX files |
| Database migrations | 26 local SQL files and 26 applied versions match exactly | Compare live catalog semantics and object privileges |
| RLS / grants / RPC | Route-level owner dependencies observed | Full live policies, grants, SECURITY DEFINER and search_path audit |
| Tests | Relevant backend and frontend test files inventoried | Map tests to each contract and obtain passing run evidence |

## 6. Current CI state

The documentation commit `730efb40c0842575c8843e99089cea2bc074e053` triggered workflow run **584** (`MyTwin Production CI`). At the time of this snapshot, GitHub reported the run as **queued** with no conclusion. Do not treat it as passed until the run reaches a terminal successful conclusion.

## 7. Exit gate

Phase 2 remains open until the complete traceability matrix exists for every route and capability, the live database catalog and authorization model have been captured, runtime route registration has been verified, all gaps have owners/actions, and the corresponding automated checks pass.
