# Twin Eye Sprint 4 — Persistent Task Runtime

## Purpose

This sprint adds a durable execution substrate between task planning and the existing Execution Gateway. It does not introduce a second tool registry, a second approval service, or direct operating-system access.

The caller currently supplies an explicit plan. AI-generated planning, autonomous background scheduling, and device-native executors remain later work.

## Architecture

- \`agent_task_runs.py\`: authenticated HTTP API.
- \`task_runtime.py\`: validates dependency graphs, persists runs, claims steps, invokes the existing ToolExecutor, and resumes after approval.
- \`ExecutionGateway\`: remains the mandatory policy and approval boundary for every tool call.
- Supabase RPCs: provide transactional creation, atomic step leasing, state transitions, approval resolution, and cancellation.
- \`twin_task_runs\` and \`twin_task_steps\`: durable owner-scoped records.

## API

### Create a run

\`POST /api/agent/runs\`

Requires the authenticated session and an \`Idempotency-Key\` header (8–128 characters).

Example:

\`\`\`json
{
  "title": "Prepare and execute a research task",
  "steps": [
    {
      "step_key": "research",
      "tool_name": "study",
      "message": "Research the requested subject",
      "depends_on": []
    },
    {
      "step_key": "synthesize",
      "tool_name": "business",
      "message": "Synthesize the findings",
      "depends_on": ["research"]
    }
  ]
}
\`\`\`

Only registered tools are accepted. A run is limited to 32 steps. Step keys must be unique; dependencies must exist; self-dependencies and cycles are rejected. Reusing an idempotency key with a different plan is rejected.

### Read, advance, and cancel

- \`GET /api/agent/runs/{run_id}\`
- \`POST /api/agent/runs/{run_id}/advance\`
- \`POST /api/agent/runs/{run_id}/cancel\`

Advance executes at most eight steps per request. It stops at a required approval, failure, cancellation, or terminal state. A later advance resumes from persisted state. The current API is request-driven; it is not a background worker.

### Approval integration

The existing approval endpoints remain authoritative:

- \`POST /api/agent/approvals/{approval_id}/approve\`
- \`POST /api/agent/approvals/{approval_id}/deny\`

When a step requests approval, its approval ID is persisted. A successful approval resolves the waiting step and returns the run to a resumable state. Denial or failed execution marks the step failed. Audit-pending execution is not automatically retried, avoiding duplicate side effects.

## Persistence and concurrency

- Run creation and step insertion occur in one database function transaction.
- A unique owner/idempotency constraint prevents duplicate runs.
- Request fingerprints reject reuse of an idempotency key with a different plan.
- Ready steps are claimed with \`FOR UPDATE SKIP LOCKED\`.
- A 90-second lease and per-claim token prevent stale workers from completing a step they no longer own.
- Cancellation is rejected while a step is actively running; pending and approval-waiting work can be cancelled, and linked pending approvals are revoked.
- Expired leases can be reclaimed up to three attempts; exhausted leases fail the run.
- Dependency completion is checked in the database before a step can be claimed.
- Every read and mutation is scoped to the authenticated user.
- Authenticated database roles have read-only RLS access; writes and RPC execution are restricted to the service role.

## Required migration

Apply \`20261219000500_persistent_task_runtime.sql\` after the Sprint 3 migrations.

Do not deploy the API before the migration is applied to the target Supabase environment.

## Validation scope

The CI workflow now explicitly includes:
- Task DAG validation and cycle rejection.
- Idempotent run creation and server-derived ownership.
- Ordered step execution.
- Approval pause behavior.
- Failure stop behavior.
- Atomic lease and owner-scoping migration contract.
- Existing Execution Gateway, consent, billing, and user-scope regression suites.

## Not yet delivered

- AI planner that turns natural-language goals into a validated plan.
- Background worker, queue, scheduled retries, and distributed worker fleet.
- Compensation/saga logic for multi-step workflows with irreversible partial side effects.
- Windows desktop agent.
- Android native agent.
- Screen control, accessibility automation, and OS-level execution adapters.
- Device enrollment, signed agent identity, secure command channel, and attestation.
- Production migration, deployment, and real-device validation.

This sprint is the persistent orchestration foundation. It is not a claim that autonomous cross-device execution is complete.
