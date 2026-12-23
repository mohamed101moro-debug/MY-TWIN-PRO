# Phase 2 — Screen → Service → API → Database Traceability

- Repository: `mohamed101moro-debug/MY-TWIN-PRO`
- Branch: `audit/live-http-jwt-redteam-2026-12-20`
- Scope: source-level traceability baseline; runtime behavior remains subject to CI and authenticated integration tests.
- Production data was not modified while preparing this document.

## 1. Screen and capability inventory

### Expo Router entry points

| Route | Responsibility | Primary dependencies |
|---|---|---|
| `app/_layout.tsx` | Root navigation, theme and global app shell | Expo Router, app theme |
| `app/index.tsx` | Launch/intro transition | Router |
| `app/session-restore.tsx` | Session recovery gate | `authService.checkSessionRestore` |
| `app/genesis.tsx` | Login, signup and Google sign-in | `authService`, `lib/auth` |
| `app/forgot-password.tsx` | Password recovery | `authService.forgotPassword` |
| `app/living-world.tsx` | Main authenticated surface and conversation | `httpClient`, `useTwinStore`, `useTwinBrain`, `useVoicePresence`, StateBus, EventBus, Twin Eye service |
| `app/paywall.tsx` | Subscription and purchase surface | Commerce/IAP and billing services; reachability still requires route-level test |

### Main living-world composition

The authenticated screen composes nine capability surfaces:

| Capability | Frontend component | Backend API prefix |
|---|---|---|
| Study | `src/world/StudyCapability.tsx` | `/api/study` |
| Developer Lab | `src/world/DeveloperLabCapability.tsx` | `/api/code-lab` |
| Business | `src/world/BusinessCapability.tsx` | `/api/business` |
| Content Creator | `src/world/ContentCreatorCapability.tsx` | `/api/creator` |
| Dreams | `src/world/DreamCapability.tsx` | `/api/dreams` |
| Life Coach | `src/world/LifeCoachCapability.tsx` | `/api/life-coach` |
| Task Manager | `src/world/TaskManagerCapability.tsx` | `/api/pass` |
| AI Image | `src/world/AIImageCapability.tsx` | `/api/image-lab` |
| Smart Home | `src/world/SmartHomeCapability.tsx` | `/api/smart-home` |

The main screen also uses `SoulObservatory`, `ConsciousBeing`, file storage, economy, voice, device presence and Twin Eye integration. Capability components share `EventBus`, `UnifiedBrainBridge`, `CapabilityResolver` and `EconomyEngine`; they are not nine isolated applications.

## 2. Frontend state and service ownership

### Hooks used by the main screen and capability surfaces

- `useTwinBrain(userId, lang)`
- `useVoicePresence()`
- `useTwinStore()`
- `useRTL()`
- Capability-specific UI state is local to the corresponding capability component.

### Store inventory

- `useAwarenessStore`
- `useCapabilityStore`
- `useConversationStore`
- `useCreditsStore`
- `useProjectStore`
- `useRelationshipStore`
- `useTwinCoreStore`
- `useTwinStore` (facade over the stores above)

Account switching in `authService` resets account-scoped stores before hydrating the new user and restores the tier from `/api/billing/status`. The full read/write ownership matrix for each store still requires runtime tests for persistence and cross-account reset.

### Shared service layer

- `lib/httpClient.ts`: bearer token, refresh-once behavior, safe retry policy (read-only requests only), timeout and upload/streaming.
- `src/services/authService.ts`: login/signup/session restore/logout and account hydration.
- `src/services/twinApi.ts`: shared twin API calls.
- `src/services/TwinEyeIntegrationService.ts`: consent read/write, Twin Eye context/AI catalog/AI execution, approved memory events, perception snapshots, agent task runs and approvals.
- `src/services/CommercePlugin.ts`, `lib/iapService.ts`, `SubscriptionService.ts`: native IAP and billing.
- `FileStorageService.ts`, `EconomyEngine.ts`, `AdService.ts`, `RewardedAdService.ts`, `ReferralService.ts`: storage, economy, ads and referrals.

## 3. Main-screen API contract observed

The main screen issues these requests through the shared HTTP client:

| Endpoint | Purpose | Backend route module |
|---|---|---|
| `GET /api/ritual/next` | Daily ritual text | `ritual_routes.py` |
| `GET /api/economy/overview` | Economy/gating summary | `economy_routes.py` |
| `POST /api/economy/push-token` | Register push token | `economy_routes.py` |
| `GET /api/economy/energy/status` | Energy refresh | `economy_routes.py` |
| `GET /api/system/status` | Runtime status | `system_routes.py` |
| `POST /api/perception/snapshot` | Consent-scoped device snapshot | `perception_snapshot.py` |
| `GET /api/memories` and memory subresources | Memory views | `memories.py` |
| `GET /api/goals` | Goal list | `goals.py` |
| `GET /api/dreams/history/{user_id}` | Dream history | `dream_routes.py` |
| `GET /api/files` | User file list | `files.py` |
| `POST /api/stt/transcribe` | Speech transcription | `stt_routes.py` |

Capability endpoint paths inspected include:
- Study: `/api/study/start`, `/answer`, `/questions`, `/end`, `/explain`.
- Developer Lab: `/api/code-lab/analyze-idea`, `/review-code`, `/start-project`, `/debug`, `/generate-devops`, `/generate-code`.
- Business: `/api/business/generate-ideas`, `/analyze-market`, `/feasibility`, `/canvas`, `/marketing-plan`, `/pricing`, `/growth-plan`, `/build-brand`, `/assess-risks`, `/full-plan`.
- Content Creator: `/api/creator/outline`, `/write`, `/edit/*`, `/seo/*`, `/ad-copy`, `/story/*`, `/research`, `/fact-check`, `/calendar`, `/critic/review`, `/repurpose`.
- Dreams: `/api/dreams/interpret`, `/dna/{user_id}`, `/patterns/{user_id}`, `/symbols`, `/forecast/{user_id}`, `/history/{user_id}`.
- Life Coach: `/api/life-coach/session`, `/assess-goal`, `/nutrition`, `/fitness`, `/sleep`, `/decision`, `/financial`, `/career`, `/relationship`.
- Task Manager: `/api/pass/tasks`, `/tasks/create`, `/tasks/complete`, `/tasks/reopen`.
- AI Image: `/api/image-lab/generate`, `/enhance-prompt`, `/analyze`, `/edit`.
- Smart Home: `/api/smart-home/command`, `/status`, `/environment/{user_id}`, `/automation/suggest`, `/predictions/{user_id}`.

This is source-level path matching, not a claim that each operation has passed a live positive/negative test.

## 4. Backend router registration findings

The runtime entry point is `backend/main.py`, which mounts the central `app.api.routes.api_router`. The registry in `backend/app/api/routes/__init__.py` uses duplicate-safe registration.

**Defect found and fixed on this branch:** `billing_routes.py` was imported but its router was not registered. This left the compatibility purchase verification and RTDN routes unreachable despite the implementation existing. The router is now included in the central registry, and `test_route_registry_contract.py` now requires:
- `POST /api/billing/purchase/verify`
- `POST /api/billing/rtdn`

The existing duplicate-method/path contract test remains in place. CI must pass before this repair is considered verified.

## 5. Canonical memory and database mapping

| Capability/data flow | Canonical persistence |
|---|---|
| User emotional/episodic memories | `public.emotional_memory` |
| Identity traits | `public.identity_model` |
| Relationship continuity | `public.relationship_memory` |
| Person graph | `public.person_nodes`, `public.person_emotion_links` |
| Memory graph | `public.memory_graph_nodes`, `public.memory_graph_edges` |
| Conversation archive | `public.raw_conversation_archive` |
| Learning/knowledge context | `public.user_knowledge_state` and learning feature state |
| Account identity | `public.profiles`, `public.twin_entity_identity` |
| Cognitive continuity | `public.twin_internal_states`, `public.lifecycle_intention_receipts` |
| Persistent governed tasks | `public.twin_task_runs`, `public.twin_task_steps` |
| User goals | `public.user_goals` |
| Projects | `public.projects` |

### TCMA adapter defects found and fixed on this branch

1. Capability retrieval previously delegated to general memory retrieval without filtering by `arabic_category`. That could return the same recent memories for every capability and manufacture false cross-capability links. Retrieval now filters by both owner and exact capability category, and applies the user's memory-retention window.
2. Several feature engines were passed `unified_memory_engine` as their memory client, but the engine did not implement the feature persistence interface (`store_entity`, `get_entity`, `get_entity_list`, `append_to_list`, interaction/context/identity helpers). The missing adapter methods are now implemented against the canonical `emotional_memory` table with deterministic owner-scoped entity keys, Postgres upserts, append-only collection snapshots where history is expected, and owner-filtered reads.
3. Regression tests were added for capability isolation, entity round-trips, owner isolation, append-only histories and list persistence. Baseline evidence at commit `a8920d6` (CI run `50680039677`): 245 backend tests passed, 0 skipped, 21 warnings; frontend checks and Android Gradle/Kotlin compile also passed. The CI test database is a TCMA contract fixture, not a full production migration replay.

## 6. Migration and test-environment boundary

The production database reports 32 applied migration versions and the current branch contains the matching 32 SQL filenames. This ledger match is not proof that a clean database can be reconstructed: the earliest version-named files assume `public.profiles` and other application tables already exist, while no earlier base-schema migration creates those tables.

To avoid inventing historical SQL or touching production, the CI workflow uses a disposable local Supabase stack and a dedicated TCMA contract schema (`scripts/ci_tcma_schema.sql`) for TCMA integration tests. This test schema is deliberately limited to the tables used by the TCMA integration suite; it is **not** a replacement for the full production schema or a successful full migration replay. The workflow temporarily isolates the incomplete historical migration directory only while starting the disposable test stack, restores the repository migrations immediately afterward, and never connects to the production Supabase project.

A complete clean-room migration replay remains open until the original base-schema migrations or a verified schema snapshot are restored to source control.

## 7. Current phase status and closure criteria

Phase 2 is **partially complete**. The structural route/component/service/database map is now recorded. Closure still requires:
1. Every frontend action mapped to exact HTTP method, path, payload, response contract, auth dependency and backend handler.
2. Every store/hook mapped to its owner, persistence source, hydration/reset behavior and account-isolation test.
3. Every backend data access mapped to table/RPC/storage bucket, owner predicate and RLS/service-role rule.
4. Automated contract checks for all frontend endpoint strings, including dynamic route builders.
5. Positive, negative, empty, offline, retry, persistence and cross-user isolation tests for every capability.

Smart Home remains a proposal/suggestion path until a real, consent-gated device adapter and execution acknowledgement are implemented. Twin Eye desktop/mobile agents and physical-device checks are tracked separately; Android compilation does not certify those agents.
