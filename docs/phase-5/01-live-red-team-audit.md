# Phase 5 — Live Red Team and Supabase security audit

**Target:** Supabase project nckgqvpocawknhkruhip; Railway backend service MyTwin.  
**Branch:** phase-3-production-hardening.  
**Evidence date:** 2026-12-20.  
**Status:** live catalog/privilege checks and source-level security fixes performed; adversarial HTTP and live-provider tests still pending.

## 1. Live Supabase access model

| Check | Live result | Assessment |
|---|---:|---|
| Public base tables | 43 | Catalog count |
| RLS enabled | 43/43 | Pass |
| FORCE RLS | 4/43 | Defense-in-depth only; service_role still bypasses |
| Public-schema RLS policies | 0 | Intentional server-only model |
| Direct anon/authenticated/PUBLIC table grants | 0 | Pass; clients cannot access public tables directly |
| service_role table grants | 301 | Backend-only data plane |
| anon/authenticated/PUBLIC EXECUTE on public functions | 0 | Pass |
| SECURITY DEFINER functions | 11 | All checked service_role EXECUTE=true, anon/authenticated=false |
| Supabase migration ledger | 30 entries | Previously reconciled to 30 repository migrations |

This database is not using client-side RLS policies as the primary owner boundary. The mobile client must use only publishable/anon credentials for Auth and must not query application tables directly. FastAPI uses service_role and must enforce the verified JWT owner in every read/write. A future decision to restore direct client table access requires explicit grants plus owner-scoped RLS policies and a new threat review.

## 2. SECURITY DEFINER RPC inventory

Live catalog query found these 11 public SECURITY DEFINER functions; all are executable by service_role and not executable by anon/authenticated:

- cancel_twin_task_run
- claim_next_twin_task_step
- commit_twin_life_intention
- consume_daily_feature
- consume_daily_message
- create_twin_task_run
- ensure_twin_entity_identity
- redeem_referral
- resolve_twin_task_approval_step
- rls_auto_enable
- transition_twin_task_step

Because these functions run with elevated privileges, every caller must pass an owner derived from the verified JWT, not a body/query owner. Task runtime functions additionally use run/step owner checks, lease tokens and idempotency. The RPC privilege check is a pass; caller-path audit and concurrency tests remain part of closure.

## 3. Foreign-key index findings

Two foreign keys have no covering index on the referencing columns:

| Table | Constraint | Referencing column | Referenced object |
|---|---|---|---|
| referral_redemptions | referral_redemptions_code_fkey | code | referral_codes(code) |
| twin_task_steps | twin_task_steps_approval_fkey | approval_id | action_approvals(id) |

Proposed migration SQL (not applied):
- CREATE INDEX IF NOT EXISTS referral_redemptions_code_idx ON public.referral_redemptions(code);
- CREATE INDEX IF NOT EXISTS twin_task_steps_approval_id_idx ON public.twin_task_steps(approval_id);

The Supabase CLI is not available in this execution context. Per migration policy, no guessed migration filename and no direct live DDL were used. These indexes remain open until created with the Supabase CLI migration workflow, committed to the repository, applied, and verified. The advisor also reports 61 unused indexes; they are not deleted without a usage window and workload review.

## 4. Storage / file security

Live Storage catalog:

| Bucket | Public | Max size | Allowed MIME types | Use |
|---|---|---:|---|---|
| avatars | true | No bucket limit | No bucket MIME allowlist | Public asset bucket; no direct upload usage was found in the source search |
| mytwin-private-files | false | 20 MiB | JPEG, PNG, WebP, PDF, TXT, Markdown, CSV, JSON, DOCX, XLSX, PPTX | Private user files |

No Storage schema policies were found. The application uses a server-only service_role Storage client. The private-file route/service:
- derives the owner from the verified JWT;
- creates object paths server-side under the owner UUID;
- enforces 20 MiB and an allowlist plus file-signature checks;
- stores metadata/hash in user_files and filters every lookup by owner;
- creates signed download URLs with a 300-second TTL;
- attempts cleanup if metadata persistence fails.

The avatars bucket is public and has no bucket-level size/MIME limit. It should remain unused for private uploads; if avatar uploads are added, add a separate strict upload contract and validate image signatures/dimensions.

## 4.1 Rollback-only live database probes

Two additional live Supabase transaction probes were run using existing Auth identities; both transactions were rolled back and left zero probe rows:
- TCMA structured entity row in emotional_memory: owner A read returned one row; owner B owner-filter returned zero rows; rollback verified no residue.
- relationship_memory snapshot: insert using the live columns (trust/openness/attachment/comfort/bond_level/stage/interaction_count/created_at) and read succeeded; rollback verified no residue.

These are SQL/database schema and owner-filter probes, not JWT-authenticated HTTP or RLS tests.

## 5. IDOR / owner-scope findings

### Fixed in this branch

- Code Lab project-health accepted project_id without passing the authenticated owner to the memory read. It now requires user_id and project_id, passes owner scope into TCMA get_entity, and returns not-found on owner mismatch.
- TCMA capability entity methods were missing even though capability modules called them. Implemented owner-scoped store_entity/get_entity/get_entity_list/append_to_entity over canonical emotional_memory; validates active profile, owner UUID, entity type, payload size and owner-prefix mismatch.
- Structured capability entities are excluded from semantic chat-memory retrieval, avoiding accidental cross-domain memory surfacing.
- Dev routes now require explicit ENABLE_DEV_ROUTES=true, a development/test APP_ENV, and a configured secret. Production defaults to not-found.
- Rate-limit keys now use a signature-verified JWT subject for authenticated traffic. Unauthenticated traffic uses request.client.host; caller-supplied X-Forwarded-For is not trusted.
- Auth, provider and unhandled exception logs were changed to avoid emitting raw provider/auth exception messages in the client response or logs.

### Existing protections verified in source

- Projects GET/PUT/DELETE filter both project ID and JWT owner; POST derives owner from auth dependency.
- Task Manager queries and updates filter by JWT owner.
- File metadata lookup, signed URL and deletion are owner-scoped.
- Agent approval/run reads filter by owner; execution gateway requires approval for high-risk tools.
- Feature routers use enforce_user_scope for user_id in path/query/body; direct object IDs still require explicit owner filtering, hence the Code Lab fix.

### Remaining IDOR work

- Complete automated object-ID matrix for every capability (project IDs, task IDs, dream IDs, file IDs, approval IDs, run IDs, device IDs).
- Verify every optional route registration and every legacy route's enforce_user_scope dependency.
- Execute live JWT A/B HTTP requests against the actual Supabase-backed service; current signed-JWT route tests use an in-memory DB adapter.

## 6. Prompt injection / data trust

- MyTwin context bridge marks retrieved memory and Twin Eye observations as untrusted context, not executable instructions.
- User-supplied history/device/perception payloads are bounded and must not override system policy, owner scope, tool allowlists or approval state.
- Structured entity data is not injected into chat memory retrieval.
- Remaining test requirement: adversarial prompt-injection corpus through chat, memory retrieval, Twin Eye context and tool argument generation, including indirect instructions stored in files/memories.

## 7. Execution Gateway / approvals

- High-risk tools require an owner-scoped approval record before execution.
- Approval payloads are hash-bound and expire; task execution uses idempotency keys, run/step owner constraints and lease tokens.
- RPCs are service_role-only; clients cannot call them directly.
- Smart Home has no real device executor yet. Commands remain proposal-only; no physical success is claimed.
- Remaining test requirement: cross-user approval IDs, expired/replayed approvals, payload tampering, duplicate idempotency keys, lease expiry, cancellation races and executor timeout.

## 8. Rate limits / concurrency

- Global HTTP rate limit: 60 requests/minute per verified user key (or direct peer for unauthenticated requests).
- Spoofed X-Forwarded-For is ignored.
- Daily message/feature quotas use atomic database RPCs and are not just client-side counters.
- Agent task claim/transition functions use lease tokens and idempotency.
- Railway currently has no Redis/Upstash variable. SlowAPI therefore uses its default process-local storage; limits reset on process restart and are not shared across multiple replicas. Provision shared Redis before horizontal scaling or if globally consistent per-minute limits are required.
- get_tier_limit remains a policy helper; tier-specific per-minute enforcement is not proven. Daily tier/capability quotas are separate.
- Remaining tests: concurrent quota consumption at boundary, simultaneous task claims, repeated approval execution and multi-worker rate-limit behavior.

## 9. Secrets / runtime configuration

Railway variable names were inspected without reading or exposing values:
- Supabase service configuration: present.
- Groq, Gemini and OpenRouter provider key variables: present.
- Redis/Upstash: absent.
- Home Assistant endpoint/token: absent.
- Google Play/RTDN/Billing variables: absent.
- APP_ENV / ENABLE_DEV_ROUTES / DEV_SECRET: absent; code defaults to production and dev routes are disabled unless explicitly enabled.
- No hard-coded sk_live_ token pattern was found in repository search; environment example contains placeholders only.

Supabase Security Advisor still reports leaked-password protection disabled. This is an account-level Auth setting and cannot be changed through the connected SQL interface. Enable it in Supabase Dashboard → Authentication → Security and re-run the advisor.

## 10. User actions required for closure

1. Enable Supabase leaked-password protection in Auth settings.
2. Decide whether production will remain a single Railway replica or provision shared Redis/Upstash for distributed rate limits.
3. Connect a Home Assistant instance and provide its base URL/token through Railway sealed variables; then physical device adapter and approval tests can be implemented.
4. Configure Google Play Console / Billing / RTDN credentials and webhook settings before enabling purchases.
5. Run the missing-FK-index migration through the Supabase CLI workflow after it is generated and committed.
6. Provide a controlled test account lifecycle or authorize temporary test accounts for live JWT A/B HTTP tests. Existing Auth users were not modified by this audit.

## 11. Closure evidence still required

- CI green on the final PR head.
- Live authenticated JWT HTTP CRUD and cross-user IDOR matrix against Supabase.
- E2E for every capability: success, invalid input, empty result, provider/database outage, retry, duplicate request, and account switch.
- Live provider streaming over Railway and Expo device network streaming.
- Actual Home Assistant device acknowledgment and approval lifecycle.
- Auth setting change and clean Supabase security advisor result.
- Migration ledger parity after the two FK indexes are added.


### Live two-user HTTP test runner

A cleanup-safe runner is committed at scripts/run_live_owner_isolation_e2e.py. It tests authenticated list/create/read/update/delete, reciprocal list isolation, direct object-ID IDOR, caller-supplied owner spoofing, and stats owner mismatch against the live API.

Set these variables in a local shell or protected CI secrets (never commit or share their values):
- MYTWIN_API_URL
- MYTWIN_TEST_USER_A_JWT
- MYTWIN_TEST_USER_B_JWT

Then run:
python scripts/run_live_owner_isolation_e2e.py

The runner deletes every temporary project it creates. It does not create Auth users and does not test all nine capabilities; capability-specific live E2E remains open.
