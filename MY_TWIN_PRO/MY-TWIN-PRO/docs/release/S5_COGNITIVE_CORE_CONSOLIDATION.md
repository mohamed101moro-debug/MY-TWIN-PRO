# MyTwin S5 — Cognitive Core Consolidation

## Scope
S5 consolidates the conversational backbone and establishes the first production-oriented Presence Client boundary without creating a second cognitive engine.

### Closed in S5
- `/api/chat` and `/api/chat/stream` are two transports over the same canonical `UnifiedTwinBrain.process` pipeline; neither is a second brain.
- The obsolete `/api/v2/chat` unified-chat route was removed rather than left disabled.
- Frontend lifecycle observation is evidence-only (`LIFE_EVIDENCE`).
- Lifecycle classification is deterministic and backend-authoritative.
- `TwinInternalState` remains the sole persistence authority.
- `CognitiveState` is a bounded projection contract, not a second state store.
- `/api/twin/state` derives identity from the authenticated JWT instead of a caller-supplied user id.
- `PresenceClient` owns device sensor projection; `PresenceBridge` coordinates lifecycle/presentation rather than sensor interpretation.

## Canonical interaction path

```text
Device / UI
  -> PresenceClient / chat request
  -> /api/chat
  -> UnifiedTwinBrain.process (buffered or token callback)
  -> Memory / Identity / Relationship / Cognitive Context
  -> TwinInternalState
  -> one TCMA persistence pass + response/cognitive_state
  -> StateBus
  -> Presence rendering
```

## Lifecycle evidence path

```text
Sensors + device lifecycle
  -> LIFE_EVIDENCE
  -> LifeIntentionBridge
  -> POST /api/twin/life-intention
  -> normalize_evidence
  -> derive_lifecycle_intention
  -> derive_meaning
  -> TwinInternalState persistence
  -> PresenceBinding
  -> StateBus
```

The frontend does not classify `rest`, `reduce_presence`, or `stay_present` anymore.

## Canonical authority after Phase 4 hardening
- Auth principal: Supabase Auth `auth.users.id`.
- User-selected Twin presentation: `profiles.twin_name`, `twin_gender`, `twin_style`.
- Evolving MyTwin identity: `twin_internal_states.personality_dna` and `continuity_snapshot.identity`.
- Entity passport/constitution provenance remains in `twin_entity_identity`; the user identity model is not merged into MyTwin self-identity.
- Conversational and structured capability memory use the TCMA `emotional_memory` store. Structured entities use a reserved namespace and are excluded from semantic chat retrieval.
- Twin Eye context reads the canonical MyTwin identity, relationship and TCMA context; it does not own a parallel memory store.
- `SoulKernel` is a post-interaction/background event orchestrator. The duplicate `InteractionPipelineEngine` chat path and unused backend `app.core.soul_kernel` module were removed.
- Streaming uses provider token streams (Groq/OpenRouter/Gemini), a safety look-behind, and the same brain persistence pass. It does not convert a completed response into fake chunks.

## Explicit non-goals
S5 does not claim subjective consciousness. It does not add autonomous action, dream generation, or a new emotion engine. Those require later policy/initiative stages.

## Verification
- S5 + S4.1 + S4 + S3 + Life Loop targeted suite: 30/30 PASS.
- Python compileall: PASS.
- AppState lifecycle verifier: 9/9 PASS.
- Dormant engine safety verifier: all PASS.
- Life Loop closure verifier: all PASS.
- Reconciled backbone verifier: 12/12 PASS.

## External gates still required
Real Railway/Supabase migration + restart verification, complete TypeScript dependency-resolved typecheck, and EAS/mobile runtime verification remain release gates. This package is an integrated release candidate, not a production-verified build.
