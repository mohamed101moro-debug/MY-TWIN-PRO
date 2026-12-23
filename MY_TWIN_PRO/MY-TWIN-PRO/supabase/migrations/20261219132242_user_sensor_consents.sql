-- Explicit consent for device sensors and personal context.
create table if not exists public.user_consents (
    user_id uuid not null references auth.users(id) on delete cascade,
    scope text not null check (scope in ('camera','microphone','screen','location','calendar','activity')),
    granted boolean not null default false,
    granted_at timestamptz,
    expires_at timestamptz not null,
    updated_at timestamptz not null default now(),
    primary key (user_id, scope)
);

create index if not exists idx_user_consents_active
    on public.user_consents (user_id, scope, expires_at)
    where granted = true;

alter table public.user_consents enable row level security;

drop policy if exists user_consents_select_own on public.user_consents;
create policy user_consents_select_own
    on public.user_consents for select to authenticated
    using ((select auth.uid()) = user_id);

revoke all on public.user_consents from anon, authenticated;
grant select (user_id, scope, granted, granted_at, expires_at, updated_at)
    on public.user_consents to authenticated;
