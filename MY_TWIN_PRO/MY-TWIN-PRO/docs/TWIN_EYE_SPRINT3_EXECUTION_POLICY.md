# Twin Eye Sprint 3 — Execution Policy, Approvals, and Security

## Scope delivered in this branch

This branch establishes the safety and ownership boundary required before Twin Eye can execute actions across devices.

### Execution policy

- Every registered tool has explicit risk, capability, side-effect, and tier metadata.
- New tools default to critical risk, approval required, and no capabilities. An unclassified tool is therefore denied.
- Unknown capabilities are denied.
- Low-risk and explicitly allowlisted internal capabilities may run without a confirmation prompt.
- High/critical actions, sensitive capability classes, and tools marked \`requires_approval\` must pass through the approval service.
- Tool execution is routed through \`ExecutionGateway\`; the executor callback is invoked only after policy allows it or after a valid approval is claimed.
- Approval persistence failure blocks the action. There is no fail-open path.

### Approval lifecycle

Endpoints:

- \`GET /api/agent/approvals\`
- \`POST /api/agent/approvals/{approval_id}/approve\`
- \`POST /api/agent/approvals/{approval_id}/deny\`

Properties:

- Approval records are scoped to the authenticated user.
- Requests expire after five minutes.
- Identical pending requests are deduplicated within the expiry window.
- Approval is claimed atomically before execution to prevent duplicate execution.
- The current subscription tier is rechecked at approval time.
- Only the trusted backend service role can write approval state or read the stored action payload.
- Authenticated clients can read only their own sanitized approval metadata.

### Sensor consent

Endpoints:

- \`GET /api/consent\`
- \`POST /api/consent\`

Supported scopes: \`camera\`, \`microphone\`, \`screen\`, \`location\`, \`calendar\`, \`activity\`.

Consent is denied by default and expires within a maximum of 30 days. Revocation is represented by setting \`granted=false\`.

Current enforcement:

- Vision image processing requires camera consent.
- Location-aware processing requires location consent.
- Speech-to-text requires microphone consent.
- Perception snapshots require the matching consent for camera, microphone, location, calendar, and activity fields.
- The perception endpoints persist derived summaries/metadata, not raw camera or microphone recordings.

### User ownership and API security

A shared request guard compares every supplied \`user_id\` in path parameters, query parameters, and JSON request bodies with the authenticated identity. Legacy routes that still accept a client user ID cannot use it to access another account.

The guard is applied to the legacy business, creator, dream, coaching, graph, recommendation, relationship, report, project, smart-home, avatar, awareness, code-lab, consciousness, fingerprint, image-lab, metadata, relationship-economy, study, sync, STT, and challenge route groups.

Additional fixes:

- PASS task routes derive identity from the authenticated session.
- PASS task update and delete operations filter by both task ID and owner ID.
- PASS task creation fails closed if the database write fails.
- Development routes are disabled outside explicit development/test environments and require a configured secret header.
- Training-admin secrets are accepted through a header, not a query string, and missing secrets fail closed.
- Unified chat, system snapshots, vision, and legacy TTS now require authenticated identity.

### Subscription and purchase security

- Effective subscription tier is derived from a live, unexpired database subscription record. Stale cache values cannot preserve expired premium access.
- The recursive subscription-expiry check has been removed.
- Purchase verification is server-side and uses the canonical Google Play verifier.
- Legacy purchase endpoints delegate to the canonical verifier; client-supplied tier values are ignored.
- Purchase tokens are hashed and claimed through a unique token-claim record to prevent replay from extending a subscription.
- Restore reapplies the original verified expiry; it does not grant a new duration.
- One-time trial eligibility is persisted in the profile, not only in process memory.
- The unauthenticated RTDN handler is disabled with HTTP 501 until Pub/Sub OIDC verification and reconciliation are implemented.

## Supabase migrations required

Apply these migrations in order before deploying this branch:

1. \`20261219000100_action_approvals.sql\`
2. \`20261219000200_persistent_trial_eligibility.sql\`
3. \`20261219000300_user_sensor_consents.sql\`
4. \`20261219000400_purchase_token_claims.sql\`

The backend uses the service-role database client for trusted writes. Do not grant authenticated clients direct insert/update/delete access to approval, consent, or purchase-claim records.

## Validation evidence

GitHub Actions run: https://github.com/mohamed101moro-debug/MY-TWIN-PRO/actions/runs/50406328802

- Backend compile: passed.
- Backend tests: 79 passed.
- Architecture/lifecycle gates: passed.
- Frontend TypeScript: passed.
- Frontend Jest: passed.

## Explicitly not claimed as complete

This branch does not yet deliver a complete cross-platform device executor:

- No Windows desktop agent has been built or signed.
- No Android accessibility/service agent has been integrated.
- No native screen-control or OS-action capability is registered.
- No persistent DAG/task-run planner with automatic multi-step resume has been completed; the current AgentLoop remains a bounded tool loop.
- OAuth-linked external model accounts and per-user BYOK are not implemented.
- Google Play RTDN remains disabled pending authenticated Pub/Sub verification and reconciliation.
- Supabase migrations have not been applied to the production project.
- No Railway deployment, mobile build, device test, or production rollout has been performed.

These items remain release blockers for the full Twin Eye product. This branch is the security and approval foundation, not a claim that the entire Twin Eye roadmap is finished.
