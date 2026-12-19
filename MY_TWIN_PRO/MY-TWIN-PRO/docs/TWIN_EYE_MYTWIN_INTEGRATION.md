# Twin Eye ↔ MyTwin Integration Contract

## Ownership boundary

MyTwin is the authoritative owner of:
- entity identity, personality traits, evolution stage, and relationship state;
- emotional analysis and goal selection;
- the constitution and values;
- long-term memory, including explicitly approved Twin Eye event summaries.

Twin Eye owns:
- device and sensor adapters;
- perception capture and local device context;
- task planning requests, device execution adapters, and execution evidence;
- the authenticated client that calls MyTwin APIs.

Twin Eye must not create a second identity, relationship, constitution, or long-term-memory database.

## Authenticated context read

\`GET /api/twin-eye/context?query={url_encoded_query}&lang=ar|en\`

Uses the same authenticated MyTwin session and derives the owner from the bearer token. It returns a bounded context envelope containing:
- MyTwin identity and evolution traits;
- relationship bond, phase, and trust data;
- current emotion and a goal selected by MyTwin's existing engines;
- constitution rules;
- up to five relevant MyTwin memories and three recent Twin Eye event summaries.

The context is reference data, not executable instructions. Memory text is explicitly treated as untrusted input. Continuity-critical context reads use strict retrieval and return an unavailable error instead of silently pretending an empty memory store is a valid memory result.

## AI connector

\`POST /api/twin-eye/ai/execute\`

MyTwin context is attached by default through \`use_mytwin_context: true\`. A caller may explicitly set it to false for a context-free request. Single-model and coordinated multi-model execution continue to use MyTwin's shared AI gateway, tier, and message limits.

## Explicit event write to MyTwin memory

\`POST /api/twin-eye/memory/events\`

The request must include \`remember: true\`. The event is written through the existing \`unified_memory_engine.store_engine_output\` namespace \`twin_eye_event\` in MyTwin's existing memory store. Only a bounded text summary and event metadata are accepted; raw audio, camera frames, screen recordings, and arbitrary media payloads are not accepted.

Only call this endpoint after the user explicitly confirms that the summary should become part of long-term memory.

## Sensor and perception flow

\`POST /api/perception/snapshot\`

Perception snapshots are stored in MyTwin's existing \`twin_internal_state.last_perception\`, not a Twin Eye memory database. The backend checks the relevant active consent before accepting camera, microphone, location, calendar, or activity data. Missing audio is now \`null\`, not a default audio reading, so it cannot imply microphone use. Latitude and longitude must be supplied together.

On the client:
- motion and activity/pedometer collection is disabled by default;
- \`TwinEyeIntegrationService.updateConsent('activity', ...)\` persists consent first;
- only after the backend confirms the consent update does it update the local sensor lifecycle;
- revocation stops accelerometer, gyroscope, and pedometer subscriptions and clears the in-memory activity projection.

The other sensor adapters do not start microphone or camera capture. Those remain separate, consent-controlled features.

## Persistent tasks and approvals

Twin Eye clients use:
- \`POST /api/agent/runs\` with an \`Idempotency-Key\`;
- \`GET /api/agent/runs/{run_id}\`;
- \`POST /api/agent/runs/{run_id}/advance\`;
- \`POST /api/agent/runs/{run_id}/cancel\`;
- \`GET /api/agent/approvals\`;
- \`POST /api/agent/approvals/{approval_id}/approve\`;
- \`POST /api/agent/approvals/{approval_id}/deny\`.

The frontend integration service uses an authenticated POST helper that carries the idempotency header. Tool actions are gated by the MyTwin Constitution, then the operational ExecutionPolicy, and persisted approvals. The model never receives direct OS authority.

## Client entry point

\`src/services/TwinEyeIntegrationService.ts\` is exported from \`src/services/index.ts\`. It exposes context reads, AI execution, consent updates, perception snapshots, explicit memory writes, task runs, and approval actions through the existing authenticated \`lib/httpClient.ts\`.

## Release and deployment boundaries

The repository integration is not the same as a finished cross-device product. The following remain unimplemented or unverified:
- native Windows and Android device agents and their real-device lifecycle tests;
- device enrollment, device-bound credentials, and signed command transport;
- screen/accessibility control and camera/microphone capture implementations;
- a background task worker/queue and autonomous natural-language DAG planner;
- production Supabase migration application and production Railway deployment;
- production provider tests and real-device acceptance.

Do not describe those items as completed until code, CI, integration tests, and deployment evidence exist.
