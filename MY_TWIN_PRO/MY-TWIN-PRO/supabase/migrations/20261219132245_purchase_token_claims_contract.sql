-- Idempotent Google Play purchase processing and safe restore.
create table if not exists public.purchase_history (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    product_id text not null,
    token_hash text not null,
    tier text not null,
    duration_days integer not null,
    expires_at timestamptz not null,
    verified_at timestamptz not null default now(),
    verification_status text not null default 'verified'
        check (verification_status in ('processing','verified','failed')),
    processed_at timestamptz
);

alter table public.purchase_history
    add column if not exists product_id text,
    add column if not exists token_hash text,
    add column if not exists tier text,
    add column if not exists duration_days integer,
    add column if not exists expires_at timestamptz,
    add column if not exists verified_at timestamptz default now(),
    add column if not exists verification_status text not null default 'verified',
    add column if not exists processed_at timestamptz;

create index if not exists idx_purchase_history_user_verified_expiry
    on public.purchase_history (user_id, verification_status, expires_at desc);

alter table public.purchase_history enable row level security;
drop policy if exists purchase_history_select_own on public.purchase_history;
create policy purchase_history_select_own
    on public.purchase_history for select to authenticated
    using ((select auth.uid()) = user_id);

revoke all on public.purchase_history from anon, authenticated;
grant select (
    id, user_id, product_id, tier, duration_days, expires_at,
    verified_at, verification_status, processed_at
) on public.purchase_history to authenticated;

create table if not exists public.purchase_token_claims (
    token_hash text primary key,
    user_id uuid not null references auth.users(id) on delete cascade,
    product_id text not null,
    status text not null check (status in ('processing','verified','failed')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

alter table public.purchase_token_claims enable row level security;
revoke all on public.purchase_token_claims from anon, authenticated;
