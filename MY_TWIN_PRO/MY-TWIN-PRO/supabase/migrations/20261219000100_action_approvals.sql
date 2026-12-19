-- User-scoped, expiring approvals for sensitive agent actions.
create table if not exists public.action_approvals (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    tool_name text not null,
    risk_level text not null check (risk_level in ('low', 'medium', 'high', 'critical')),
    summary text not null check (char_length(summary) <= 500),
    payload jsonb not null default '{}'::jsonb,
    payload_hash text not null,
    idempotency_key text not null unique,
    status text not null default 'pending'
        check (status in ('pending', 'approved', 'denied', 'executing', 'executed', 'failed', 'expired')),
    created_at timestamptz not null default now(),
    expires_at timestamptz not null,
    resolved_at timestamptz,
    executed_at timestamptz,
    result_summary text,
    error_code text
);

create index if not exists idx_action_approvals_user_status_created
    on public.action_approvals (user_id, status, created_at desc);

create index if not exists idx_action_approvals_expiry
    on public.action_approvals (expires_at)
    where status in ('pending', 'approved');

alter table public.action_approvals enable row level security;

drop policy if exists action_approvals_select_own on public.action_approvals;
create policy action_approvals_select_own
    on public.action_approvals for select to authenticated
    using ((select auth.uid()) = user_id);

-- Clients may read their own sanitized approval metadata only.
-- All writes and payload reads are performed by the trusted backend service role.
revoke all on public.action_approvals from anon, authenticated;
grant select (
    id, user_id, tool_name, risk_level, summary, status,
    created_at, expires_at, resolved_at, executed_at, result_summary, error_code
) on public.action_approvals to authenticated;
