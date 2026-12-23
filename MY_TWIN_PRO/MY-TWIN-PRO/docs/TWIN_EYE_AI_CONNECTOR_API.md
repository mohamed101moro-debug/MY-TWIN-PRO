# Twin Eye AI Connector API

This API exposes MyTwin's existing server-side model gateway to authenticated Twin Eye clients. It does not create a second memory, identity, or cognition engine.

## Authentication

Use the normal MyTwin authenticated API session (Bearer access token). The server resolves the user ID and subscription tier from the authenticated session; clients must not submit either value.

## Model catalog

`GET /api/twin-eye/ai/catalog?task=general`

Supported task values: `general`, `emotional`, `coding`, `business`, `study`, `coaching`.

The response includes:
- The model identifier in `provider/model` format.
- Provider and model names.
- `available`, indicating whether a server-side provider key is currently usable.
- The default routing order.
- The maximum parallel model count.

The catalog never returns API keys or secret material.

## Single-model execution

`POST /api/twin-eye/ai/execute`

```json
{
  "prompt": "Explain the requested task.",
  "task": "general",
  "mode": "single",
  "selected_models": ["gemini/gemini-2.5-flash"]
}
```

If `selected_models` is empty, the gateway uses its default fallback order. If one model is supplied, the gateway validates it against the task catalog and does not silently switch to a different provider when that selected model fails.

## Parallel execution

```json
{
  "prompt": "Give an independent answer to this question.",
  "task": "general",
  "mode": "parallel",
  "selected_models": [
    "groq/llama-3.3-70b-versatile",
    "gemini/gemini-2.5-flash"
  ]
}
```

Parallel mode requires two or three distinct models. Results are returned independently with model ID, provider, success state, response, latency, and a non-sensitive error code. This endpoint does not synthesize the answers; the Twin Eye client can compare them or request a later synthesis.

## Current provider scope

The current catalog is backed by server-configured credentials for Gemini, Groq, OpenRouter, and Hugging Face. Keys remain server-side. This release does not yet implement per-user BYOK credential storage, OAuth account linking, OpenAI-direct, Anthropic/Claude, xAI/Grok, or local desktop model connectors. Those require separate credential, consent, and platform-specific work.

## Limits and safety

- Prompt length is limited to 12,000 characters.
- Each execution consumes one authenticated daily message allowance.
- Parallel mode is capped at three model calls per request.
- Model IDs must be present in the server task catalog.
- Provider keys are never returned to clients.
- Provider quotas are enforced without falling back to an exhausted or failed key.
- Provider calls are asynchronous where supported; OpenAI-compatible requests use the async client.
- Exact response caching includes the user, full prompt digest, task, tier, and selected model. Emotional and coaching replies are not cached.
- Conversation cache entries are namespaced by user; cross-user semantic response reuse is disabled.
- Camera, microphone, OS actions, and device execution permissions are not part of this API. They belong to the separate perception and execution-gateway stages.

## Errors

| HTTP | Meaning |
|---|---|
| 401 | Missing or invalid authenticated session |
| 422 | Unsupported task/model or invalid single/parallel selection |
| 429 | Daily message allowance exhausted |
| 503 | Explicitly selected model/provider is unavailable |

## Ownership

MyTwin remains the source of truth for user identity, subscription tier, and long-term memory. Twin Eye consumes this API as an external model-execution capability; it must not create a duplicate MyTwin memory store.
