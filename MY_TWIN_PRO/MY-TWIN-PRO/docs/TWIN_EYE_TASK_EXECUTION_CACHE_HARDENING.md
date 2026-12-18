# Twin Eye Task Execution — Cache Safety Hardening

## Defect addressed

The shared ToolExecutor cache previously reused a result for every tool with the same user, tool name, tier, and message during the TTL window. That behavior could suppress a second real operation: a repeated request to create, update, start, or otherwise mutate state might return the first result without invoking the tool again.

## New cache contract

- A tool is cacheable only when its authoritative ToolRegistry metadata explicitly declares `side_effects: false`.
- Missing or unknown metadata is non-cacheable (fail closed).
- An explicit `cacheable: false` metadata value disables caching even for a read-only tool.
- Side-effecting tools are always invoked for each request; this layer does not claim to provide idempotency.
- Cache entries expire after five minutes.
- The in-process cache is bounded to 2,048 entries and expired entries are pruned during insertion.
- Cache keys remain scoped by user, tool, tier, and exact message.

## Why this matters to persistent task runs

A persistent task step must not be marked complete merely because a previous, unrelated task produced a matching cached response. Disabling cache reuse for side-effecting tools preserves the execution semantics expected by the task runtime.

This is not a replacement for operation-level idempotency. Tools that call external services or perform irreversible actions must still accept and enforce a stable operation idempotency key at the side-effect boundary.

## Regression coverage

`backend/tests/test_tool_executor_cache_safety.py` verifies:
- identical requests invoke a side-effecting tool twice;
- explicitly read-only tools can reuse a cached result;
- missing side-effect metadata defaults to non-cacheable;
- the cache cannot grow beyond its configured maximum.

## Validation boundary

The four focused regression tests passed in the local source-snapshot test environment. The repository's current PR #9 commit has no associated GitHub Actions run available through the workflow API, so this change must remain unmerged until the full branch CI runs against the actual PR head.
