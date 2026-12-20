# Phase 2 — Frontend-to-backend endpoint crosswalk

**Audit date:** 2026-12-20  
**Branch:** `main`  
**Method:** source inspection of the active screen, shared HTTP client, frontend services, route registry, and owning FastAPI route modules.

## 1. Primary screen: `app/living-world.tsx`

| Frontend call | Backend contract found | Registration | Mapping result |
|---|---|---|---|
| `GET /api/self/absence_summary` | No matching decorator found in `self_routes.py`; inspected routes include timeline, narrative, beliefs, inner, constitution, autonomy, audit, and autonomy consent. | `self_routes` imported as required late router | **Unmatched in inspected backend module** |
| `GET /api/ritual/next` | `GET /api/ritual/next` | `ritual_routes` imported as required late router | Matched |
| `GET /api/economy/overview` | `GET /api/economy/overview` | Core router | Matched |
| `POST /api/economy/push-token` | `POST /api/economy/push-token` | Core router | Matched |
| `GET /api/economy/energy/status` | `GET /api/economy/energy/status` | Core router | Matched |
| `GET /api/system/status` | `GET /api/system/status` | Core router | Matched |
| `POST /api/perception/snapshot` | `POST /api/perception/snapshot` | Core router | Matched |
| `GET /api/memories?user_id=…` | `GET /api/memories/` | Core router | Path matched; ownership must be enforced server-side |
| `GET /api/goals?user_id=…` | `GET /api/goals/` | Optional import in registry | Path matched if optional module imports successfully |
| `GET /api/dreams/history/{user_id}` | `GET /api/dreams/history/{user_id}` | Core router | Matched; route declares user-scope and feature-flag dependencies |
| `GET /api/files?limit=30&offset=0` | `GET /api/files` | Required late router | Matched |
| `POST /api/stt/transcribe` | No matching decorator was confirmed in the inspected `stt_routes.py` during this pass. | Optional import | **Requires runtime/OpenAPI verification** |

The screen also uses `useTwinBrain`, `useVoicePresence`, `TwinEyeIntegrationService`, `FileStorageService`, `EconomyEngine`, device-presence engines, and local event/state buses. These are part of the capability graph and must not be mistaken for HTTP-backed features.

## 2. Shared service contracts

| Service call | Backend contract found | Result |
|---|---|---|
| `POST /api/auth/login` | `auth.py: POST /api/auth/login` | Matched |
| `POST /api/auth/signup` | `auth.py: POST /api/auth/signup` | Matched |
| `POST /api/auth/forgot-password` | `auth.py: POST /api/auth/forgot-password` | Matched |
| `GET /api/auth/verify-token` | `auth.py: GET /api/auth/verify-token` | Matched |
| `POST /api/chat` | `chat.py: POST /api/chat` | Matched |
| `POST /api/chat/stream` | No streaming decorator in inspected `chat.py`; `unified_chat.py` exists but is not explicitly included in the central router registry. | **Unmatched unless mounted elsewhere** |
| `GET /api/twin/state` | `twin_state_routes.py: GET /api/twin/state` | Optional router; mount must be proven |
| `GET /api/memories?user_id=…` | `memories.py: GET /api/memories/` | Matched path; ownership validation required |
| `POST /api/memories` | Inspected route is `POST /api/memories/store`; no root POST decorator was found. | **Path mismatch** |
| `GET /api/relationship` | `relationship.py` exposes `/api/relationship/state`, `/attachment`, `/health`, `/people`, and `/journey`. | **Path mismatch** |
| `GET /api/relationship/insights` | No matching decorator found in inspected `relationship.py`. | **Unmatched in inspected module** |

## 3. Router registration classes

The active entrypoint is `backend/main.py`; it includes the central `api_router`.

- **Core registration:** auth, chat, memories, profile, study, code lab, business, creator, dreams, life coach, image lab, smart home, task manager, economy, ads, billing, referral, perception snapshot, push, system, challenge, Twin Eye AI, agent approvals, consent, and agent task runs.
- **Optional registration:** goals, feedback, graph, fingerprint, passport, awareness, consciousness, onboarding, account, admin, avatar, sync, projects, STT, recommendations, stats, relationship economy, twin state, and dev. An optional import exception is logged and skipped.
- **Required late imports:** vision, ritual, self, TTS routes, and files. Failure to import `ritual_routes` or `files` raises during registry construction; the other late imports are warning-and-skip.

A route file is not proof of a mounted endpoint. Runtime OpenAPI/route enumeration is the final registration evidence.

## 4. Required corrections / verification tickets

| ID | Finding | Required owner / next stage |
|---|---|---|
| P2-API-01 | `/api/self/absence_summary` has no matching route in inspected self router | Stage 3 capability closure |
| P2-API-02 | `/api/chat/stream` not declared in inspected chat router; alternate module not in central registry | Stage 3; decide supported streaming contract |
| P2-API-03 | Frontend posts memory to `/api/memories`, backend inspected contract is `/api/memories/store` | Stage 3 |
| P2-API-04 | Twin API calls `/api/relationship` and `/api/relationship/insights`; inspected backend exposes different paths | Stage 3 |
| P2-API-05 | `/api/goals` and `/api/twin/state` depend on optional router import | Stage 3 runtime registration verification |
| P2-API-06 | `/api/stt/transcribe` registration and contract not confirmed | Stage 3 |
| P2-SEC-01 | Frontend sends caller-supplied `user_id` in multiple requests | Stage 5 identity/IDOR audit |
| P2-SEC-02 | 21 RLS-enabled tables have no policies but retain anon/authenticated grants | Stage 5 access-model review; see 05-live-database-access-audit.md |

## 5. Interpretation

These findings are contract mismatches or registration uncertainties, not proof that every request currently fails: some routes may be mounted through another module, compatibility aliases, or runtime configuration. They must be resolved with route enumeration and request-level tests before declaring the affected capabilities operational.

No endpoint, API payload, database policy, or production configuration was changed during this mapping pass.


## 6. Current branch verification addendum — 2026-12-20

The earlier tables above preserve the original source-inspection snapshot. The following mismatches were subsequently resolved on `phase-3-production-hardening` and are no longer current findings:

- The unsupported Living World `GET /api/self/absence_summary` call was removed rather than redirected to unrelated data.
- Chat streaming now has a registered `POST /api/chat/stream` SSE endpoint. It streams provider chunks through the same `UnifiedTwinBrain.process` pipeline as buffered `POST /api/chat`; it does not wrap a completed response into synthetic chunks.
- Memory writes use the implemented `POST /api/memories/store` contract.
- Relationship callers use the implemented `/api/relationship/state`, `/attachment`, `/health`, and `/journey` routes.
- Required capability startup and required route prefixes are included in the readiness contract; missing capability initialization or route registration causes `/ready` to return 503.
- Smart Home now exposes authenticated device discovery and an approval-gated Home Assistant adapter. Physical control remains disabled until an owner, HTTPS URL, token and explicit entity allowlist are configured.

### Current verification evidence

- Latest observed backend suite: 270 passed, 13 skipped.
- Frontend typecheck and tests: passed.
- Backend compile and all architecture gates: passed.
- Android native compile: still running at the time of this addendum; see the latest CI run before claiming success.
- The live JWT HTTP CRUD/IDOR test is present but skipped until `MYTWIN_LIVE_API_BASE_URL`, `MYTWIN_LIVE_OWNER_A_JWT`, and `MYTWIN_LIVE_OWNER_B_JWT` are configured as GitHub Actions secrets.
- Source mapping and route-level contract tests do not by themselves prove complete screen-to-database E2E for every one of the nine specialist panels.
