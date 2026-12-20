# Phase 4 — Canonical identity, memory and conversation authority

**Branch:** phase-3-production-hardening  
**Status:** implementation in branch; CI and live E2E evidence pending.

## 1. Identity authority

| Concern | Canonical source | Non-authoritative copies / consumers |
|---|---|---|
| Authenticated owner | Supabase Auth auth.users.id, verified from JWT sub | Client userId is a selector/cache hint only; it never authorizes access |
| MyTwin presentation | profiles.twin_name, twin_gender, twin_style, lang | useTwinStore holds a UI/session projection |
| Evolving MyTwin identity | twin_internal_states.personality_dna and continuity_snapshot.identity, with continuity_revision | Identity service builds a read projection; no in-memory cache is used as the authority |
| Entity passport / provenance | twin_entity_identity (identity/passport/constitution versions, origin, manifest, provenance) | It does not replace the current mutable personality state |
| User's own modeled identity | identity_model | May inform user context; it is not merged into MyTwin's self-identity |

### Defect removed

The old backend identity service queried public.twin_states. The live Supabase catalog confirmed that table does not exist. The old code silently fell back to a default identity, and the write path did not persist to a canonical table.

This branch changes the authority:
- Read presentation from profiles.
- Read evolving traits from twin_internal_states.personality_dna.
- Read identity evolution from twin_internal_states.continuity_snapshot.identity.
- Persist evolution and personality-DNA changes to twin_internal_states.
- Stop writing personality DNA as an engine-output record in TCMA.
- Stop merging identity_model user traits into MyTwin's own trait list.
- Remove the duplicate unused backend app.core.soul_kernel module.

## Relationship-state authority

Relationship dimensions and the six-stage bond progression are a separate domain state, not a second semantic memory:
- Canonical snapshot table: public.relationship_memory.
- Reads are owner-scoped and use the latest snapshot.
- A user with no relationship snapshot starts at stranger / bond 0; the system no longer invents a friend/bond-50 default.
- Each completed canonical brain interaction updates trust and computes the stage (stranger, familiar, friend, close_friend, trusted_companion, soul_twin), then appends one relationship snapshot.
- Relationship read/write failures are logged and do not silently fabricate an identity or a higher bond.

## 2. Memory authority

The canonical semantic and capability memory interface is UnifiedMemoryEngine / TCMA. Its backing store is public.emotional_memory.

| Layer | Purpose | Authority |
|---|---|---|
| Conversational memory | User and MyTwin messages, emotion, importance, category | TCMA emotional_memory |
| Structured capability entities | Projects, preferences, creator/business/study/task state | TCMA emotional_memory reserved category __TCMA_ENTITY__:{type}, owner-scoped trigger, JSON snapshot in cultural_context |
| Engine observations | Curiosity, reflection, Twin Eye event summaries, life log, prediction evidence | TCMA engine-output namespace in emotional_memory |
| Working memory | Short-lived recent interaction context | working_memory, a bounded execution layer, not a competing semantic memory |
| Raw archive | Immutable interaction/audit archive | Archive layer; not used as the semantic retrieval authority |
| World model | User/environment state used for prediction | Dedicated world-model state; not a second conversational memory |
| Frontend chat history | UI restoration and display | Local cache only; it is not passed as trusted identity or memory authority |

### Structured entity contract

- Entity types are restricted to [a-zA-Z0-9_.-]{1,80}.
- Entity IDs are bounded; serialized payloads are limited to 64 KiB.
- The owner must resolve to a UUID and must be an active, non-deleted profile.
- A UUID owner prefix in an entity key must match the explicit owner in the payload.
- Reads filter by owner, type, and entity key; caller-supplied owner mismatch is rejected.
- Writes append immutable snapshots; readers choose the latest snapshot.
- Structured entity rows are excluded from semantic chat retrieval, core-memory recall, pattern summaries, and “on this day” recall.
- No new Supabase table or migration was introduced for entity persistence.

### Twin Eye boundary

Twin Eye is a perception/action consumer of MyTwin context, not a second memory owner:
- It obtains identity through the canonical identity service.
- It obtains relationship context through the relationship service.
- It reads/writes memory through TCMA APIs and the same owner scope.
- Event summaries are stored as TCMA engine outputs, not in a parallel Twin Eye memory table.
- Execution approvals/runs are stored in their governed workflow tables; these are audit/execution records, not a competing semantic memory.

## 3. Conversation authority

The only user-message processing pipeline is UnifiedTwinBrain.process.

| Transport | Endpoint | Processing |
|---|---|---|
| Buffered | POST /api/chat | UnifiedTwinBrain.process(...) |
| Streaming | POST /api/chat/stream | The same UnifiedTwinBrain.process(..., on_token=...) with an async token callback |

Both transports share:
1. authenticated owner and server-derived tier;
2. crisis and capability preflight;
3. canonical identity and TCMA retrieval;
4. emotion, intent, relationship and behavior context;
5. one response builder / AI gateway;
6. output safety checks before memory commit;
7. one TCMA message write and one post-interaction persistence pass;
8. one response envelope and post-interaction reflection event.

### Duplicate path removed

The old SoulKernel InteractionPipelineEngine also handled user_message, delegated into UnifiedTwinBrain, then wrote working memory, raw archive, experience and world-model updates. The HTTP route could fall back to UnifiedTwinBrain after a kernel error, which risked processing a message twice after partial side effects.

This branch:
- removes InteractionPipelineEngine from the active engine registry;
- removes the unused duplicate backend app.core.soul_kernel;
- routes chat directly through UnifiedTwinBrain exactly once;
- moves the required working-memory/archive/experience/world-model writes into the canonical brain post-processing pass;
- keeps SoulKernel for post-interaction events and background orchestration, not a second chat brain.

## 4. Streaming contract

- Provider token streams: Groq/OpenRouter via OpenAI-compatible streaming; Gemini via its SSE REST endpoint.
- If no streaming-capable provider is available, the endpoint returns a stream error. It does not emit a completed response as artificial chunks.
- Once any token has been emitted, provider failure does not switch to a second provider; the stream terminates with an explicit interruption code to avoid duplicate/contradictory output.
- A 32-character safety look-behind is checked before token text is released.
- The client parser preserves partial SSE lines across network chunks, handles final envelopes/errors, refreshes one expired auth token, and uses a 120-second timeout.
- useTwinBrain accepts an onChunk callback; the Living World chat bubble is updated as tokens arrive.
- On client disconnect, the stream task is cancelled.

## 5. Tests added on this branch

- TCMA structured entity write/read/append and owner-isolation tests.
- UUID entity IDs with explicit owner scope.
- Structured entity exclusion from semantic chat retrieval.
- Canonical identity read/write/evolution tests against the actual schema shape.
- Personality DNA persistence test against twin_internal_states.
- One-brain-only chat route test.
- Provider streaming selection, pre-token fallback and post-token interruption tests.
- SSE route test proving token events precede the final envelope.
- Frontend typecheck covers the new streaming transport and callback.

Important: These tests are source-level and mocked integration tests until the latest CI run completes. They do not constitute a live provider request or a mobile device network-streaming test.

## 6. Remaining verification

- Run CI on the final PR head and fix every failure.
- Exercise a real Groq/Gemini/OpenRouter streaming request through Railway with an authenticated user.
- Verify Android/iOS Expo runtime actually exposes a streaming ReadableStream; if a target runtime buffers, use a supported native transport rather than silently degrading.
- Verify client disconnect cancels provider work and does not persist partial assistant messages.
- Verify final streamed text equals the persisted TCMA reply and final envelope.
- Verify no remaining runtime imports of retired twin_states or duplicate chat pipeline classes.
