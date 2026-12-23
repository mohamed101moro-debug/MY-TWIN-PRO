# MyTwin screen, capability and service traceability matrix

**Source baseline:** `main` at `c377f254177a1df2a16a7cac257b6341d09e1724`
**Audit date:** 2026-12-20
**Disposition:** source-level mapping refreshed; live authenticated end-to-end proof remains open.

## 1. Eight Expo Router screens

| Screen | Entry / state owner | Service or local boundary | Backend contract / route | Current evidence |
|---|---|---|---|---|
| `app/_layout.tsx` | Root Stack, SafeAreaProvider, theme, ErrorBoundary | Theme and crash boundary; no domain API call | Navigation shell only | Source mapped; device lifecycle/visual QA remains open |
| `app/index.tsx` | Startup route | Routes into session restore | `/session-restore` | Source mapped |
| `app/genesis.tsx` | `useTwinStore` auth identity | `authService` | `POST /api/auth/login`, `POST /api/auth/signup` | Contract and backend auth module mapped |
| `app/session-restore.tsx` | Restore phase state | `authService.checkSessionRestore` | `GET /api/auth/verify-token` | Session restore tests exist; live token/expiry test pending |
| `app/forgot-password.tsx` | Local form state | `authService.forgotPassword` | `POST /api/auth/forgot-password` | Source/route mapped; mail delivery provider test pending |
| `app/living-world.tsx` | `useTwinStore`, `useTwinBrain`, `useVoicePresence`, StateBus, EventBus, PresenceBridge, DevicePresenceEngine | `TwinEyeIntegrationService`, `FileStorageService`, `EconomyEngine`, shared `lib/httpClient` | `/api/chat`, `/api/ritual/next`, `/api/economy/overview`, `/api/economy/push-token`, `/api/economy/energy/status`, `/api/system/status`, `/api/perception/snapshot`, `/api/memories`, `/api/goals`, `/api/dreams/history/{user_id}`, `/api/files`, `/api/stt/transcribe` | Source routes mapped; consent, device, speech and all authenticated live calls still need E2E proof |
| `app/paywall.tsx` | `useTwinStore` | `lib/iapService`, Google Play native bridge, economy overview | `GET /api/economy/overview`, `POST /api/economy/trial/start`, billing plan/status/verification routes | UI fails closed while `billing_enabled` is false; Google Play live purchase/restore not verified |
| `app/projects.tsx` | `useTwinStore`, `useProjectStore` | Owner-tagged persisted store; shared HTTP client | `GET/POST /api/projects`, `GET/PUT/DELETE /api/projects/{project_id}` | Owner-scoped backend/store regression tests exist; live two-user HTTP test pending |

## 2. Nine capability surfaces mounted in Living World

| Capability | UI component | Backend route family | Authorization / execution note |
|---|---|---|---|
| Study | `StudyCapability` | `/api/study/start`, `/api/study/questions`, `/api/study/end` | Authenticated feature routes; verify entitlement and persistence through live requests |
| Developer Lab | `DeveloperLabCapability` | `/api/code-lab/analyze-idea`, `/review-code`, `/start-project`, `/generate-devops`, `/generate-code`, `/debug` | Authenticated feature routes; output and error-envelope E2E pending |
| Business | `BusinessCapability` | `/api/business/generate-ideas`, `/analyze-market`, `/feasibility`, `/canvas`, `/marketing-plan`, `/pricing`, `/growth-plan`, `/build-brand`, `/assess-risks`, `/full-plan` | Authenticated feature routes; verify persisted project/result path |
| Content Creator | `ContentCreatorCapability` | `/api/creator/outline`, `/write`, `/edit/*`, `/seo/*`, `/ad-copy`, `/story/*`, `/research`, `/fact-check`, `/calendar`, `/critic/review`, `/repurpose` | Authenticated feature routes; verify provider failures and content limits |
| Dreams | `DreamCapability` | `/api/dreams/interpret`, `/api/dreams/history/{user_id}`, plus registered dream read routes | User identity must come from verified token; user-ID path must be checked against principal |
| Life Coach | `LifeCoachCapability` | `/api/life-coach/assess-goal`, `/decision`, `/career`, `/relationship`, `/session`, `/nutrition`, `/fitness` | Uses context-aware coaching; no unverified biometrics or financial figures are submitted |
| Task Manager | `TaskManagerCapability` | `/api/pass/tasks/create`, `GET /api/pass/tasks`, `/complete`, `/reopen` | Durable `public.tasks` persistence and owner-scoped backend; run two-user CRUD isolation test |
| AI Image | `AIImageCapability` | `/api/image-lab/enhance-prompt`, `/analyze`, `/edit`, `/generate` | Image bytes selected through Expo Image Picker; test payload limits, consent, storage and provider failures |
| Smart Home | `SmartHomeCapability` | `/api/smart-home/environment/{user_id}`, `/automation/suggest`, `/predictions/{user_id}`, `/command`, `/status` | Proposal-only: no registered physical-device executor is currently claimed; approval and hardware execution remain open |

## 3. Frontend hooks

| Hook | Main responsibility / consumer |
|---|---|
| `useBondLevel` | Relationship/bond projection |
| `useBreathAnimation` | Presence animation |
| `useDeviceContext` | Device context projection |
| `useEmotionalState` | Emotional-state projection |
| `useEntityState` | Entity state projection |
| `usePresence` | Presence lifecycle |
| `useTwinBrain` | Chat orchestration and capability intent |
| `useVoicePresence` | Microphone/voice lifecycle |

## 4. Store files

The current source tree has seven store files under `store/`: `useAwarenessStore`, `useConversationStore`, `useCreditsStore`, `useProjectStore`, `useRelationshipStore`, `useTwinCoreStore`, and `useTwinStore`. `useTwinStore.ts` also acts as a compatibility/composite facade for account-scoped stores; file count must not be confused with the number of hook exports.

Critical state boundary: `authService` resets account-scoped core, credits, conversation, relationship and awareness state on logout/account change. `useProjectStore` tags persisted cache with `ownerId`, clears on owner change, and ignores late async responses after account switching. These client guards supplement—not replace—server-side owner predicates.

## 5. Seventeen service-directory modules

| Module | Responsibility / connected boundary |
|---|---|
| `AchievementEconomy.ts` | Achievement and economy event projection |
| `AdService.ts` | Ad lifecycle / ad events |
| `CapabilityGate.ts` | Capability entitlement projection via `SubscriptionService` |
| `CommercePlugin.ts` | Native IAP bridge plus `/api/billing/health`, `/plans`, `/verify`, `/status` |
| `EconomyEngine.ts` | `/api/economy/balance`, `/rest`, `/ad-reward` and energy projection |
| `ExplorerPassBridge.ts` | Accepts time-limited server-authorized pass grants; local timer only projects expiry |
| `FileStorageService.ts` | Authenticated `/api/files` upload/list/download/delete |
| `LegalDocuments.ts` | Local legal document content; no domain API call observed |
| `PluginClient.ts` | Plugin registry and subscription lifecycle events |
| `ReferralService.ts` | `/api/referral/stats`, `/generate`, `/use`, `/rewards` |
| `RewardedAdService.ts` | Rewarded-ad flow; server reward verification must remain authoritative |
| `SubscriptionService.ts` | Subscription lifecycle orchestration over `CommercePlugin` |
| `SurpriseRewards.ts` | Local surprise/reward presentation; server must remain authority for value grants |
| `TwinEyeIntegrationService.ts` | `/api/twin-eye/*`, `/api/agent/runs/*`, `/api/agent/approvals/*`, `/api/consent`, `/api/perception/snapshot` |
| `authService.ts` | Login/signup/forgot-password/token restore and account-scoped store reset |
| `index.ts` | Barrel exports; not an independent runtime service |
| `twinApi.ts` | Chat, twin state, memory read/store and relationship facade |

## 6. Backend route registration and database boundary

- Active ASGI entrypoint: `backend/main.py`.
- Central router registry: `backend/app/api/routes/__init__.py`.
- Current registry imports core screen/capability routers directly, including goals, relationship, self, twin state, projects, STT and TTS; route-file presence alone is not sufficient—runtime `app.routes`/OpenAPI verification remains the final check.
- Backend DB access uses the service-role Supabase client. The mobile source does not directly use `supabase.from(...)` as its application data plane.
- Live Supabase posture: 43/43 public tables have RLS enabled; no public client policies or anon/authenticated table/function grants remain. Eleven SECURITY DEFINER functions were inspected; zero lacked explicit `search_path`; zero public views lacked `security_invoker`.
- Migration inventory: 30 repository SQL files and 30 live ledger entries.

## 7. Known non-closure items

1. TCMA integration tests run against a dedicated disposable local Supabase schema in CI. This remains separate from the full empty-database migration rebuild and is never a production test target.
2. Disposable-local authenticated HTTP/JWT verification has passed for account lifecycle, Projects CRUD, and two-owner isolation. Authenticated E2E against the live production API with dedicated test users has not been performed.
3. The complete `screen → hook/store → service → route → dependency → DB table/RPC → test` graph is not yet proven for every action. This document is a source map, not a runtime certification.
4. Google Play service-account JSON and Pub/Sub OIDC audience/email are absent from Railway. Purchase verification and RTDN must remain fail-closed. The RTDN route returns 503 when OIDC configuration is missing and 401 for an invalid or mismatched identity; it does not return 501 in the current code.
5. Smart Home has no physical-device executor; proposals are not device actions.
6. Supabase leaked-password protection remains disabled.
7. `main` branch protection and required status checks remain disabled.

**Closure rule:** do not mark the integration phase complete until every listed screen action has a matching mounted route or an explicit local-only boundary, every protected route has a verified token-derived owner, and positive/negative live tests pass for two isolated users.

---

## Execution evidence update — CI run #996 (2026-12-22)

- Source inventory remains **8 Expo Router screens, 9 Living World capability surfaces, 8 hooks, 7 Zustand store files, and 17 service-directory modules** as listed above.
- CI #996 passed on `main` commit `1f66b6b49a3d46f20233df30e084bb2c3b8376d5`.
- The 8/9/17 inventory is a source-level traceability map, not a claim that every action in every surface has passed end-to-end.
- New disposable-local HTTP/JWT coverage passed for account export/restore/deletion scheduling and Projects CRUD. It verifies anonymous/invalid JWT rejection, verified-principal ownership despite a spoofed `user_id` in the request body, two-owner read/update/delete isolation, export redaction, and restore behavior.
- Local account-worker integration passed for export/restore, scoped purge, and cross-owner private-file signed-URL/delete denial.
- Full database rebuild passed with 37 migrations and schema manifest checks covering 47 public tables, RLS, account lifecycle columns, and private Storage bucket.
- Remaining runtime gaps: authenticated E2E for the remaining screen actions/capability routes and all failure/empty/offline/retry states; live production JWT proof; device-level visual/lifecycle QA; real Play purchase/RTDN; physical Smart Home execution.


---

## Execution update — telemetry and runtime gates (2026-12-22)

- CI run #998 backend job passed on commit `3a9ba678cd15970f40612348c7ccb4508267c4dd`: **291 passed, 21 warnings**. The frontend job also passed; Android compile and full empty-database rebuild were still running at the time of this record.
- OpenTelemetry bootstrap was moved after all FastAPI routes and middleware are registered, because the FastAPI instrumentor discovers route handlers when it is installed. The exact commit deployed to Railway is `3a9ba678cd15970f40612348c7ccb4508267c4dd`, deployment `f5721cdc-76a0-4ed9-8948-23145e4b37e9` (SUCCESS). Runtime logs confirm exporter initialization.
- Application-owned trace coverage still shows HTTPX CLIENT spans only. A production query for SERVER spans and Railway HTTP request rows returned no rows in the observed hour; server instrumentation is therefore not certified until a real inbound request is observed after this deployment.
- Railway production has no alert monitors or project webhooks. Current dashboard blocks are RailQL query blocks, not service-metric items that accept monitors. Railway monitor creation is Pro-workspace-only; no plan upgrade or paid resource was initiated.
- The backend service is live and reports no Railway environment issues. No Cron service is deployed, no account-deletion worker was run against production, and production deletion remains disabled pending security approval.
