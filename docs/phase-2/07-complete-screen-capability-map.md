# MyTwin — Phase 2 complete screen / capability / data map

**Branch:** \`phase-3-production-hardening\`  
**Evidence basis:** source inspection of the active Expo Router screens, capability panels, shared HTTP client, FastAPI route modules, TCMA memory engine, and live Supabase catalog.  
**Status:** complete first-pass crosswalk; E2E evidence is tracked separately and is not implied by a source match.

## 1. Runtime and security conventions

- Active mobile entrypoint: Expo Router under \`app/\`.
- Active API entrypoint: \`backend/main.py\`; it mounts \`app.api.routes.api_router\`.
- Shared client transport: \`lib/httpClient.ts\`; bearer token is stored through Expo SecureStore and attached to API requests.
- Auth principal: \`get_current_user_id\` verifies the bearer token and checks that \`profiles.id\` exists, is active, and is not deleted.
- Legacy feature routers use the global \`enforce_user_scope\` dependency to compare body/query/path \`user_id\` values with the JWT principal. The task manager and newer project/file/agent routes derive the owner directly from \`get_current_user_id\`.
- Live DB access model observed on 2026-12-20: 43/43 public tables have RLS enabled; 0 public policies; 0 direct table grants to \`anon\`/\`authenticated\`/PUBLIC; 301 service-role table grants; 0 public client function EXECUTE grants. This is a server-only DB access model: FastAPI uses service-role access and must scope every operation by the verified JWT owner. RLS alone does not constrain service-role queries.

## 2. Screen inventory

| Screen / route | UI components and state | Hooks / stores / services | HTTP and backend owner | Supabase objects / fields | Read/write authorization | Test evidence |
|---|---|---|---|---|---|---|
| \`app/_layout.tsx\` | Root Stack, SafeAreaProvider, StatusBar, ErrorBoundary, initial theme | \`useAppTheme\`, \`syncInitialTheme\`, AsyncStorage theme state | No business API call in this screen | No user table directly | Theme preference is local-device state | Frontend CI only; no screen E2E |
| \`app/index.tsx\` | Splash/entry animation, ConsciousBeing, transition | Reanimated shared values, \`useAppTheme\`, StateBus, AudioMixer | Navigation to Genesis/session restore; no DB mutation | None directly | No authenticated data access | Frontend CI only |
| \`app/genesis.tsx\` | Login/signup and initial identity entry | \`useTwinStore.setAuth\`, SessionHolder, PresenceBridge, StateBus, AudioMixer, \`authService\` | \`POST /api/auth/login\`, \`POST /api/auth/signup\`; \`auth.py\` | Supabase Auth \`auth.users\`; \`profiles(id,email,full_name,twin_name,twin_gender,twin_style,lang,onboarded,status)\` | Auth provider verifies credentials; API returns JWT; profile creation is server-side | Auth route/unit tests exist; real device signup/login E2E pending |
| \`app/forgot-password.tsx\` | Email form, success/error/loading state | \`authService.forgotPassword\`, \`useAppTheme\` | \`POST /api/auth/forgot-password\`; \`auth.py\` | Supabase Auth recovery flow; no direct client table write | Email is submitted to server/Auth provider; no client-side profile write | Frontend CI; real recovery-email E2E pending |
| \`app/session-restore.tsx\` | Session search, retry, navigation/failure state | \`authService.checkSessionRestore\`, SecureStore token storage | \`GET /api/auth/verify-token\`, \`POST /api/auth/refresh\`; \`auth.py\` | \`profiles(id,status,deleted_at)\`; Auth refresh session | Principal is extracted from bearer JWT; supplied user ID is not the authority | Auth unit tests; live refresh/session E2E pending |
| \`app/paywall.tsx\` | Plan cards, prices, trial/purchase/restore state | \`useTwinStore.userId\`, \`useAppTheme\`, \`useRTL\`, \`iapService\`, \`httpClient\` | \`GET /api/economy/overview\`; \`POST /api/economy/trial/start\`; \`GET /api/billing/health\`, \`GET /api/billing/status\`; \`POST /api/billing/verify\`, \`POST /api/billing/restore\`; economy/billing routes | \`profiles(id,tier,trial_used,trial_started_at,trial_expires_at,subscription_expires,subscription_id)\`; \`daily_usage(user_id,date,usage_type,count)\`; \`purchase_history\`; \`purchase_token_claims\` | JWT owner is authoritative; purchase token verification must be server-side and idempotent | Billing tests and fail-closed AdMob/Billing gates; store purchase/RTDN production E2E pending external account setup |
| \`app/projects.tsx\` | Project list, create, refresh, update state, delete, loading/error/empty states | \`useTwinStore.userId\`; \`useProjectStore\`; AsyncStorage persistence; \`fetchProjects/addProject/updateProject/deleteProject\` | \`GET/POST /api/projects\`; \`GET/PUT/DELETE /api/projects/{project_id}\`; \`projects.py\` | \`projects(id,user_id,type,title,preview,data,tags,pinned,created_at,updated_at)\` | Every query filters by authenticated \`user_id\`; create derives owner from JWT; read/update/delete filter both project ID and owner | Signed-JWT HTTP CRUD/IDOR tests use isolated DB adapter; live DB transaction CRUD/owner-scope test passed with rollback; live JWT-to-HTTP test pending |
| \`app/living-world.tsx\` | Chat, messages, voice, perception, file panel, economy/energy, ritual, navigation to 9 capability panels | \`useTwinBrain\`, \`useVoicePresence\`, \`useTwinStore\`, StateBus, EventBus, PresenceBridge, DevicePresenceEngine; \`FileStorageService\`, \`EconomyEngine\`, \`TwinEyeIntegrationService\`; AsyncStorage chat/ritual state | Detailed subroutes below; \`chat.py\`, \`memories.py\`, \`goals.py\`, \`dream_routes.py\`, \`files.py\`, \`economy_routes.py\`, \`perception_snapshot.py\`, \`system_routes.py\`, \`ritual_routes.py\`, \`stt_routes.py\` | \`emotional_memory\`, \`working_memory\`, \`profiles\`, \`daily_usage\`, \`user_goals\`, \`reflection_insights\`, \`user_files\`, \`user_devices\`, \`twin_internal_states\`, \`user_consents\` | JWT identity required; \`enforce_user_scope\` applies to legacy user-ID routes; memory/files are filtered by authenticated owner; consent scopes must be checked server-side | Route registry, unit and component CI; complete device-to-DB E2E pending |
| \`app/not-found.tsx\` / route fallback | Expo Router fallback (if present in active route tree) | Router-level state only | No backend route | None | No user data access | Build/route tests only |

## 3. Living World — shared request map

| UI action | Frontend call | Backend contract / feature | DB objects and important fields | Authorization |
|---|---|---|---|---|
| Send chat message | \`useTwinBrain → UnifiedBrainBridge → POST /api/chat\` | \`chat.py\` → Soul Kernel, fallback \`unified_brain\` | \`working_memory(user_id,message,reply,emotion,created_at)\`; TCMA \`emotional_memory(user_id,expressed_text,real_emotion,importance,arabic_category,trigger,cultural_context,created_at)\`; \`twin_internal_states\`; relationship state | \`get_current_user_id\` + effective tier; owner passed from JWT |
| Get recent memories | \`GET /api/memories\` | \`memories.py\` | \`emotional_memory\` filtered by \`user_id\`; engine namespace via \`arabic_category\` | JWT owner filter |
| Store memory | \`POST /api/memories/store\` via UnifiedBrainBridge | \`memories.py\` | Canonical TCMA \`emotional_memory\` | JWT owner; client does not supply authoritative owner |
| Goals | \`GET /api/goals\` | \`goals.py\` optional import registration | \`user_goals(id,user_id,title,status,progress,category,priority,deadline,created_at,updated_at)\` | JWT owner; runtime registration must be checked |
| Dream history | \`GET /api/dreams/history/{userId}\` | \`dream_routes.py\` | \`reflection_insights(id,user_id,insight_type,insight_text,confidence,related_emotion,language,occurrence_count,first_observed,last_observed)\` | Router-level \`enforce_user_scope\`; query/path owner must equal JWT |
| Files list/upload/download/delete | \`FileStorageService\` → \`/api/files\`, \`/api/files/{id}/download\`, \`/api/files/{id}\` | \`files.py\` + \`FileStorage\` | \`user_files(id,user_id,bucket_id,object_path,file_name,mime_type,size_bytes,sha256,created_at)\`; private Supabase Storage bucket | All operations take JWT owner; signed URL and delete are generated only after owner-scoped metadata lookup |
| Economy overview | \`GET /api/economy/overview\` | \`economy_routes.py\` | \`profiles\`, \`daily_usage\`, \`purchase_history\` | JWT owner |
| Push registration | \`POST /api/economy/push-token\` | \`economy_routes.py\` + push token registrar | \`profiles(push_token,device_platform,push_token_updated_at)\`, \`user_devices\` | JWT owner; token is user-scoped |
| Energy status | \`GET /api/economy/energy/status\` | \`economy_routes.py\` + energy engine | \`profiles(tier,twin_energy)\`, \`daily_usage\` | JWT owner + tier |
| System status | \`GET /api/system/status\` | \`system_routes.py\` | Runtime state; no direct user table confirmed in this call | Auth and route-specific status exposure review |
| Perception snapshot | \`POST /api/perception/snapshot\` | \`perception_snapshot.py\` | Consent-scoped perception/state data; downstream state write must be verified per consent scope | JWT owner + consent scope; local field filtering is not a substitute for server enforcement |
| Ritual | \`GET /api/ritual/next\` | \`ritual_routes.py\` | Ritual/continuity state; exact persistence path is owned by ritual service | JWT required; user-specific read |
| Speech-to-text | \`POST /api/stt/transcribe\` | \`stt_routes.py\` optional registration | External transcription provider; no persistent table confirmed | JWT required; audio payload limits and retention need E2E verification |

## 4. Nine specialist capability panels

All nine panels are rendered from \`app/living-world.tsx\`. They share the same theme/RTL, EventBus, CapabilityResolver, EconomyEngine, and the current user's \`useTwinStore.userId\`; most call the shared \`httpClient\` directly. The router-level \`enforce_user_scope\` dependency requires an authenticated bearer token and rejects mismatched user IDs in JSON body, query, or path.

| Capability panel | Frontend actions / endpoints | Backend route and feature owner | Persisted state / DB mapping | Read/write rules | Test status |
|---|---|---|---|---|---|
| Study | \`POST /api/study/start\`; backend also exposes answer/end/questions/explain/dashboard | \`study_routes.py\` → \`athena\`, learning memory/model | \`user_knowledge_state(user_id,concept,mastery,updated_at)\`; \`user_knowledge(user_id,knowledge_graph,updated_at)\`; structured learning entities in TCMA \`emotional_memory\` | Router \`enforce_user_scope\`; feature quota gate on generation; dashboard path owner checked | Route registry + unit tests; success/failure/empty/offline E2E pending |
| Code Lab | \`POST /api/code-lab/analyze-idea\`, \`review-code\`, \`start-project\`, \`debug\`, \`generate-devops\`; project-health now requires \`user_id\` + \`project_id\` | \`code_lab_routes.py\` → \`CodeLabOrchestrator\`, \`ProjectBrain\` | Structured entity type \`code_project\` in canonical TCMA store; snapshots use \`emotional_memory(user_id,trigger,arabic_category,cultural_context,created_at)\` | Router \`enforce_user_scope\`; project context read additionally checks JWT owner against entity owner; foreign project returns not-found | IDOR regression tests added; full feature E2E pending |
| Business | \`/api/business/generate-ideas\`, \`analyze-market\`, \`feasibility\`, \`canvas\`, \`marketing-plan\`, \`pricing\`, \`growth-plan\`, \`build-brand\`, \`assess-risks\`, \`full-plan\` | \`business_routes.py\` → \`GrowthHive\` and specialist brains | Structured entities such as \`business_project\`, \`growth_plan\`, \`founder_profile\`, \`sales_plan\`, \`brand_identity\`, \`market_analysis\`, \`risk_assessment\` in canonical TCMA store | Router \`enforce_user_scope\`; quota gate on generation; all entity reads must remain owner-keyed | Route registration + scope tests; full E2E pending |
| Creator | \`/api/creator/outline\`, \`write\`, \`edit/*\`, \`seo/*\`, \`ad-copy\`, \`story/*\`, \`research\`, \`fact-check\`, \`calendar\`, \`critic/review\`, \`repurpose\` | \`creator_routes.py\` → \`CreatorOrchestrator\`, editor, planner, story, style, research | Structured entities \`creative_project\`, \`brand_voice\`, \`story_character\`, \`content_calendar\`, \`user_writing_style\` in canonical TCMA store | Router \`enforce_user_scope\`; quota gate; entity keys include owner scope | Route registration + scope tests; full E2E pending |
| Dreams | \`POST /api/dreams/interpret\`; \`GET /dna/{user_id}\`, \`patterns/{user_id}\`, \`symbols\`, \`forecast/{user_id}\`, \`history/{user_id}\` | \`dream_routes.py\` → \`DreamOrchestrator\`, dream graph/timeline/forecast/personality | \`reflection_insights\` for dream insight records; structured dream entities/events in canonical TCMA | Router \`enforce_user_scope\` + \`dreams_enabled\` feature flag; quota gate on write/generation | Route tests and sanitized fallback; full E2E pending |
| Life Coach | \`/api/life-coach/session\`, \`assess-goal\`, \`decision\`, \`career\`, \`relationship\`, plus nutrition/fitness/sleep/financial/preventive | \`life_coach_routes.py\` → \`LifeCoachOrchestrator\` | TCMA context and capability entities; goals use \`user_goals\` where the goal engine writes them | Router \`enforce_user_scope\` + \`coaching_enabled\`; quota gate | Route tests; domain-specific success/failure/empty/offline E2E pending |
| Task Manager / PASS | \`GET /api/pass/tasks\`; \`POST /tasks/create\`, \`complete\`, \`reopen\`; \`GET /dashboard\`, \`habits\`; \`POST /habits/track\` | \`task_manager_routes.py\` → \`PASSOrchestrator\`, habit intelligence | \`tasks(id,user_id,title,due_date,priority,category,notes,status,created_at,updated_at)\`; structured habits in TCMA | Every task query/update filters by JWT \`user_id\`; no caller-supplied owner accepted in TaskCreate | Existing owner-scoped task tests; full screen E2E pending |
| Image Lab | \`POST /api/image-lab/generate\`, \`enhance-prompt\`, \`analyze\`, \`edit\`; dashboard | \`image_lab_routes.py\` → \`ImageLabOrchestrator\`, visual memory/project manager | \`visual_prefs\`, \`image_favorites\`, \`visual_character\` structured entities in canonical TCMA; generated binary storage/provider is external and must be separately verified | Router \`enforce_user_scope\` + \`vision_enabled\`; JWT owner is injected for generate/enhance; analyze/edit require body owner to match JWT | Route registration and request-scope tests; provider/storage E2E pending |
| Smart Home | \`POST /api/smart-home/command\`; \`GET /status\`, \`environment/{user_id}\`, \`predictions/{user_id}\`; \`POST /automation/suggest\` | \`smart_home_routes.py\` → \`SmartHomeOrchestrator\`, environment/predictive/automation | Environment states and patterns in canonical TCMA; no production physical-device adapter/table has been proven | Router \`enforce_user_scope\`; command remains proposal-only and must not report physical success without an adapter + device acknowledgment | Proposal/approval tests; real Home Assistant device E2E blocked on user setup and adapter implementation |

## 5. Canonical persistence contracts discovered

### MyTwin conversational and structured memory

The active TCMA engine is \`backend/app/memory/unified_memory.py\`; its canonical backing table is \`emotional_memory\`.

- Conversational records use \`user_id\`, \`expressed_text\`, \`expressed_emotion\`, \`real_emotion\`, \`intensity\`, \`confidence\`, \`valence\`, \`importance\`, \`created_at\`, and optional category/person links.
- Engine outputs use the same table with \`arabic_category\` as the engine namespace and a bounded \`[ENGINE:…]\` marker.
- New structured capability entity snapshots use reserved \`arabic_category = __TCMA_ENTITY__:{entity_type}\`, \`trigger = entity_id\`, and JSON in \`cultural_context\`; the owner remains the row's \`user_id\`.
- Structured entities are excluded from semantic chat-memory retrieval so project metadata, settings, and capability state do not surface as user conversation memories.
- Entity reads/writes verify an active \`profiles\` owner and scope by owner + entity type + entity key. Writes are append-only snapshots; readers select the newest snapshot.

### Identity / continuity

- Auth identity: Supabase Auth \`auth.users.id\`.
- User-selected MyTwin presentation settings: \`profiles.twin_name\`, \`twin_gender\`, \`twin_style\`, \`lang\`.
- MyTwin evolving self-state: \`twin_internal_states.personality_dna\`, \`continuity_snapshot.identity\`, \`continuity_revision\`, \`maturity_level\`.
- Digital passport / provenance: \`twin_entity_identity(entity_id,user_id,identity_version,passport_version,constitution_version,origin,capability_manifest,provenance)\`.
- User's own identity model: \`identity_model\`; it is not the MyTwin entity identity and must not be merged into MyTwin's self-identity as a competing source.
- The retired \`twin_states\` table does not exist in the live database. The old identity service referenced it and silently defaulted; the branch now reads/writes canonical \`twin_internal_states\` + \`profiles\`.

### Execution / approvals

- \`action_approvals(id,user_id,tool_name,risk_level,summary,payload,payload_hash,idempotency_key,status,created_at,expires_at,resolved_at,executed_at,result_summary,error_code)\`.
- \`twin_task_runs(id,user_id,title,status,idempotency_key,request_fingerprint,created_at,updated_at,started_at,completed_at,error_code)\`.
- \`twin_task_steps(id,run_id,user_id,step_key,tool_name,message,depends_on,status,attempts,approval_id,output,error_code,lease_token,lease_until,created_at,started_at,finished_at)\`.
- The existing Execution Gateway requires explicit approval for high-risk tools and owner-scopes approval/run reads. Physical device execution is not available until a real adapter is registered and verified.

## 6. Integration status / test evidence

- Latest observed CI run for the current branch head: backend compilation and all architecture gates passed; backend suite reported 270 passed and 13 skipped. The 13 skips include the 12 isolated-DB integration cases and the new live HTTP test because its three secrets were not configured.
- Frontend typecheck and tests passed on the same CI run. Android native compilation was still in progress at the last captured check; no pass is claimed until its job concludes.
- Authenticated project HTTP tests with signed test JWTs and an in-memory adapter prove route-level identity and owner filtering, not live Supabase HTTP.
- A separate live Supabase SQL transaction test inserted, read, owner-filtered, updated, and deleted a temporary project inside a rolled-back transaction; no test rows remained. This is database-level CRUD, not JWT HTTP E2E.
- Added `test_live_authenticated_project_http.py`: it targets the existing deployed API/database, uses two dedicated signed JWTs, checks owner CRUD and cross-user GET/PUT/DELETE denial, and cleans up its unique project row. It is opt-in and was skipped because the live JWT secrets were not configured.
- Smart Home adapter/approval UI and true SSE streaming have automated contract tests. Real Home Assistant hardware and full provider-to-device E2E remain external gates.
- Every capability still needs success, validation failure, empty state, DB/provider outage, retry, and repeated-submit/idempotency E2E coverage. The map does not claim these flows have all passed.

## 7. Open integration tickets

| ID | Current state | Closure evidence still required |
|---|---|---|
| P2-MAP-01 | First-pass screen/capability map is documented; secondary local events and all secondary actions are not fully traced | Complete every action → hook/store → service → route → table/field trace |
| P2-E2E-01 | Live HTTP JWT test harness added; not run because dedicated JWT secrets are absent | Configure two dedicated test-user JWT secrets and run against current Railway API + Supabase; confirm cleanup |
| P2-E2E-02 | Partial route/contract tests exist; all nine panel workflows are not yet E2E-complete | Success, validation failure, empty state, DB/provider outage, retry, repeated-submit/idempotency and persisted-row assertions per panel |
| P2-RUNTIME-01 | CI readiness tests now require all nine capabilities and route prefixes; production deployment inventory not yet checked on this branch | Deploy after approval, then compare live `app.routes` / OpenAPI and `/ready` |
| P2-IDENTITY-01 | Twin Eye reads canonical MyTwin identity and TCMA; no duplicate Twin Eye memory store | Final repository-wide static search for retired `twin_states` references and stale identity caches |
| P2-STREAM-01 | True SSE route and incremental token callback use canonical UnifiedTwinBrain; contract tests pass | Production provider smoke test including disconnect/cancel, moderation and persistence |
| P2-SMART-01 | Home Assistant adapter is implemented behind Execution Gateway with owner, entity allowlist, approval and state verification; no physical device is configured in Railway | Configure four Railway variables and pass a real device discovery/approve/verify/deny/outage/expiry smoke test |
| P2-SEC-01 | Project, task, files, Smart Home and approval ownership tests cover selected object IDs; exhaustive route sweep remains open | Cross-user IDOR tests for every caller-controlled object identifier |
| P2-SEC-02 | Live DB access model is documented; RLS is enabled but client grants/policies require deliberate server-only review | Complete RPC grants, Storage bucket/signed URL, upload validation, rate-limit/concurrency and secret audit |


## 8. Phase 4 implementation delta on this branch

- \`UnifiedTwinBrain.process\` is now the only conversational processing path for both buffered and streaming HTTP responses.
- The duplicate SoulKernel \`user_message\` interaction pipeline was removed from the active engine registry; SoulKernel remains the event/background orchestrator and receives \`interaction_complete\` after the canonical brain finishes.
- Canonical brain persistence now owns TCMA chat memory, personality DNA, experience events, working memory, raw archive and world-model updates. The HTTP route no longer repeats those writes.
- \`/api/chat/stream\` passes an async token callback into the same brain call; it does not run a separate memory or identity pipeline.
- The mobile chat hook supplies an \`onChunk\` callback and updates the current assistant message incrementally.
- Streaming uses a short safety look-behind and rejects provider interruption rather than switching provider after partial output. It never wraps a completed response into fake chunks.
- \`TwinInternalState.update_personality_dna\` now reads/writes \`twin_internal_states.personality_dna\`; TCMA remains the conversational and capability-entity memory source.

### SmartHomeCapability UI implementation update

The Smart Home panel now includes:
- owner-bound Home Assistant connection status and device discovery;
- allowlisted per-domain action buttons;
- a pending approval card showing the exact entity ID and service;
- explicit approve-and-execute or deny actions through the shared approvals API;
- a success state only when the backend reports a verified device state;
- local device, session, and pending-approval state clearing when the signed-in user changes.

The UI does not execute device commands directly. It queues a request, waits for the user's approval, and displays success only after server-side state verification.
