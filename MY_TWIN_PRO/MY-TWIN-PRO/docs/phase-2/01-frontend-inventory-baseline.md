# Phase 2 — Application Traceability
## Deliverable 01: Frontend Inventory Baseline

- Repository: `mohamed101moro-debug/MY-TWIN-PRO`
- Branch: `main`
- Application root: `MY_TWIN_PRO/MY-TWIN-PRO/`
- Inventory source: recursive Git tree for `main`
- Inventory status: **initial structural inventory; implementation tracing is in progress**
- No production database writes or schema changes were performed for this inventory.

## 1. Route files discovered

The Expo Router route directory currently contains these seven files:

| Route file | Initial classification | Evidence / follow-up |
|---|---|---|
| `app/_layout.tsx` | Root navigation and application shell | Explicit Stack declarations inspected |
| `app/index.tsx` | Intro / launch screen | Navigates to `/session-restore` |
| `app/session-restore.tsx` | Session restoration entry | Must trace auth/session resolution |
| `app/genesis.tsx` | Onboarding / sign-in / account creation | Calls `authService.login` and `authService.signup` |
| `app/forgot-password.tsx` | Password recovery | Endpoint and confirmation behavior pending |
| `app/living-world.tsx` | Main authenticated application surface | Large composite screen; capability-level decomposition required |
| `app/paywall.tsx` | Subscription / purchase surface | File exists; explicit Stack.Screen declaration not present in inspected `_layout.tsx`; route reachability must be confirmed |

### Root navigation declarations observed

The root Stack explicitly declares: `index`, `genesis`, `forgot-password`, `session-restore`, and `living-world`.

The route file `paywall.tsx` exists but is not explicitly declared in the inspected Stack. This is recorded as a navigation-registration/reachability verification item, not yet classified as a defect.

## 2. Frontend structural inventory

### Shared components
- `components/AdModal.tsx`
- `components/ErrorBoundary.tsx`
- `components/FeatureErrorBoundary.tsx`
- `components/LimitReachedModal.tsx`
- `components/ThemeToggle.tsx`
- `components/Toast.tsx`

### Hooks
- `src/hooks/useBondLevel.ts`
- `src/hooks/useBreathAnimation.ts`
- `src/hooks/useDeviceContext.ts`
- `src/hooks/useEmotionalState.ts`
- `src/hooks/useEntityState.ts`
- `src/hooks/usePresence.ts`
- `src/hooks/useTwinBrain.ts`
- `src/hooks/useVoicePresence.ts`

### Stores
- `store/useAwarenessStore.ts`
- `store/useCapabilityStore.ts`
- `store/useConversationStore.ts`
- `store/useCreditsStore.ts`
- `store/useProjectStore.ts`
- `store/useRelationshipStore.ts`
- `store/useTwinCoreStore.ts`
- `store/useTwinStore.ts`

### Frontend service layer
- `src/services/AchievementEconomy.ts`
- `src/services/AdService.ts`
- `src/services/CapabilityGate.ts`
- `src/services/CommercePlugin.ts`
- `src/services/EconomyEngine.ts`
- `src/services/ExplorerPassBridge.ts`
- `src/services/FileStorageService.ts`
- `src/services/LegalDocuments.ts`
- `src/services/PluginClient.ts`
- `src/services/ReferralService.ts`
- `src/services/RewardedAdService.ts`
- `src/services/SubscriptionService.ts`
- `src/services/SurpriseRewards.ts`
- `src/services/TwinEyeIntegrationService.ts`
- `src/services/authService.ts`
- `src/services/twinApi.ts`

### Shared infrastructure inspected
- `lib/apiConfig.ts`: public API origin configuration; fallback points to the production Railway host.
- `lib/httpClient.ts`: common HTTP client, bearer token attachment, refresh attempt, retry/timeout, streaming, and multipart upload.
- `lib/auth.ts`: secure token/user storage and auth API calls.
- `app/_layout.tsx`: root stack, theme initialization, and crash recovery behavior.
- `app/genesis.tsx`: login/signup UI calls the frontend `authService`.
- `app/index.tsx`: launch animation then route replacement to session restoration.

## 3. Backend route inventory

The recursive repository tree contains the following route modules under `backend/app/api/routes/` (module presence only; route registration and endpoint contracts are the next tracing task):

`account.py`, `admin.py`, `admin_routes.py`, `ads.py`, `agent_approvals.py`, `agent_task_runs.py`, `ai_trainer_routes.py`, `auth.py`, `avatar_routes.py`, `awareness_routes.py`, `awareness_score_routes.py`, `billing.py`, `billing_routes.py`, `business_routes.py`, `challenge_routes.py`, `chat.py`, `code_lab_routes.py`, `consciousness_routes.py`, `consent_routes.py`, `creator_routes.py`, `dev.py`, `dream_routes.py`, `economy_routes.py`, `feedback.py`, `files.py`, `fingerprint_routes.py`, `goals.py`, `graph_routes.py`, `image_lab_routes.py`, `life_coach_routes.py`, `memories.py`, `meta_routes.py`, `onboarding.py`, `passport_routes.py`, `perception_snapshot.py`, `profile.py`, `projects.py`, `push.py`, `recommendations.py`, `referral.py`, `relationship.py`, `relationship_economy_routes.py`, `reports.py`, `ritual_routes.py`, `self_routes.py`, `smart_home_routes.py`, `stats.py`, `stt_routes.py`, `study_routes.py`, `sync_routes.py`, `system_routes.py`, `task_manager_routes.py`, `tts.py`, `tts_routes.py`, `twin_eye_ai.py`, `twin_state_routes.py`, `unified_chat.py`, `vision_routes.py`.

A route module existing in the tree does **not** prove that it is imported, mounted, reachable, or called by the frontend. Those claims require code-level tracing.

## 4. API origin and authentication observations

- `lib/apiConfig.ts` defines `API_BASE_URL` from `EXPO_PUBLIC_API_URL`, falling back to `https://my-twin-pro-production.up.railway.app`.
- `lib/httpClient.ts` adds the stored bearer token to requests, attempts one refresh after an authenticated 401 (excluding auth entry points), and provides retry/timeout helpers.
- `lib/auth.ts` stores access token and user ID in Expo SecureStore and calls `/api/auth/login`, `/api/auth/signup`, and `/api/auth/google`.
- The signup flow shown in `app/genesis.tsx` handles an email-confirmation response without immediately entering the authenticated application.

These are source observations only. Backend compatibility, refresh-token rotation semantics, and endpoint response schemas remain to be verified.

## 5. Database migration baseline

Supabase project `nckgqvpocawknhkruhip` currently reports 26 applied migrations. The repository contains 26 SQL migration files under `supabase/migrations/`, including the three historical source files previously restored to the repository:

- `20261023205148_p0_lifecycle_columns_and_private_table_lockdown.sql`
- `20261023205513_revoke_client_execute_rls_event_function.sql`
- `20261023210130_p0_revoke_non_row_level_client_privileges.sql`

The current applied migration versions and repository filenames align as a 26-entry set in the inventory captured for this phase. This is a migration-ledger comparison only; it does not certify that every table/column/RPC used by the application has been mapped.

## 6. Open traceability items

1. Inspect `backend/main.py` and identify the actual FastAPI app factory, router imports, prefixes, and mounted routers.
2. Trace each route file to its exact HTTP method/path, auth dependency, request/response schema, service, and database access.
3. Decompose `app/living-world.tsx` into its visible capabilities/wings and map each interaction to the frontend service/API call.
4. Inspect `src/services/twinApi.ts`, `authService.ts`, and all other API clients to find direct calls that bypass `lib/httpClient.ts`.
5. Inspect all eight stores and eight hooks for state ownership, persistence, duplication, and screen usage.
6. Map database tables, columns, foreign keys, RPCs, RLS policies, and storage buckets to concrete backend call sites.
7. Determine whether `paywall.tsx` is reachable and whether its billing actions match mounted backend endpoints.
8. Add evidence-backed test status for each mapped flow; do not mark a flow tested based only on file presence or successful application startup.

## 7. Evidence and scope limits

- The route, component, hook, store, and service lists above are based on the repository's recursive Git tree on `main`.
- Source observations are based on direct inspection of the files named in section 4 and the root layout/auth/launch files.
- No source code, database schema, production records, or runtime configuration was changed.
- No production data was queried or modified as part of this frontend inventory.
- This deliverable is the first baseline artifact for Phase 2, not the completed traceability map.
