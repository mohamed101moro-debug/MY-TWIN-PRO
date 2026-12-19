-- Align production Supabase schema with the active MyTwin API contracts.
-- Additive migration: preserves existing rows and removes client-side write paths
-- for server-authoritative usage and purchase records.

alter table public.profiles
  add column if not exists trial_used boolean not null default false,
  add column if not exists trial_started_at timestamptz,
  add column if not exists trial_expires_at timestamptz,
  add column if not exists subscription_id text;

alter table public.user_goals
  add column if not exists priority integer not null default 1,
  add column if not exists deadline timestamptz;

create index if not exists idx_user_goals_owner_created
  on public.user_goals (user_id, created_at desc);

alter table public.purchase_history
  add column if not exists token_hash char(64),
  add column if not exists expires_at timestamptz,
  add column if not exists verification_status text not null default 'verified',
  add column if not exists processed_at timestamptz;

update public.purchase_history
set token_hash = encode(extensions.digest(purchase_token, 'sha256'), 'hex')
where token_hash is null and purchase_token is not null;

update public.purchase_history
set expires_at = verified_at + make_interval(days => greatest(coalesce(duration_days, 30), 1))
where expires_at is null and verified_at is not null;

update public.purchase_history
set processed_at = verified_at
where processed_at is null and verified_at is not null;

alter table public.purchase_history
  drop constraint if exists purchase_history_verification_status_check;
alter table public.purchase_history
  add constraint purchase_history_verification_status_check
  check (verification_status in ('processing', 'verified', 'failed'));

create unique index if not exists idx_purchase_history_token_hash_unique
  on public.purchase_history (token_hash)
  where token_hash is not null;

create index if not exists idx_purchase_history_user_expiry
  on public.purchase_history (user_id, expires_at desc);

create table if not exists public.purchase_token_claims (
  token_hash char(64) primary key
    check (token_hash ~ '^[0-9a-f]{64}$'),
  user_id uuid not null references public.profiles(id) on delete cascade,
  product_id text not null,
  status text not null check (status in ('processing', 'verified', 'failed')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists idx_purchase_token_claims_user
  on public.purchase_token_claims (user_id, created_at desc);
alter table public.purchase_token_claims enable row level security;
revoke all on public.purchase_token_claims from anon, authenticated;
grant all on public.purchase_token_claims to service_role;

create table if not exists public.referral_codes (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null unique references public.profiles(id) on delete cascade,
  code text not null unique check (char_length(code) between 3 and 32),
  created_at timestamptz not null default now()
);
create index if not exists idx_referral_codes_code on public.referral_codes (code);

insert into public.referral_codes (user_id, code)
select p.id, p.referral_code
from public.profiles p
where p.referral_code is not null
  and btrim(p.referral_code) <> ''
  and not exists (
    select 1 from public.profiles p2
    where p2.referral_code = p.referral_code and p2.id <> p.id
  )
on conflict do nothing;

create table if not exists public.referral_rewards (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  type text not null check (type in ('points', 'messages')),
  amount integer not null check (amount > 0),
  description text not null,
  created_at timestamptz not null default now()
);
create index if not exists idx_referral_rewards_user_created
  on public.referral_rewards (user_id, created_at desc);

create table if not exists public.referral_redemptions (
  id uuid primary key default gen_random_uuid(),
  referrer_id uuid not null references public.profiles(id) on delete cascade,
  referred_user_id uuid not null unique references public.profiles(id) on delete cascade,
  code text not null references public.referral_codes(code) on update cascade on delete restrict,
  redeemed_at timestamptz not null default now(),
  constraint referral_no_self_referral check (referrer_id <> referred_user_id)
);
create index if not exists idx_referral_redemptions_referrer
  on public.referral_redemptions (referrer_id, redeemed_at desc);

alter table public.referral_codes enable row level security;
alter table public.referral_rewards enable row level security;
alter table public.referral_redemptions enable row level security;

drop policy if exists referral_codes_select_own on public.referral_codes;
create policy referral_codes_select_own on public.referral_codes
  for select to authenticated using ((select auth.uid()) = user_id);
drop policy if exists referral_rewards_select_own on public.referral_rewards;
create policy referral_rewards_select_own on public.referral_rewards
  for select to authenticated using ((select auth.uid()) = user_id);

revoke all on public.referral_codes, public.referral_rewards, public.referral_redemptions
  from anon, authenticated;
grant select on public.referral_codes, public.referral_rewards to authenticated;
grant all on public.referral_codes, public.referral_rewards, public.referral_redemptions
  to service_role;

-- The backend owns daily usage accounting. Clients may read only their own counters.
drop policy if exists "Users can delete their own daily_usage" on public.daily_usage;
drop policy if exists "Users can insert their own daily_usage" on public.daily_usage;
drop policy if exists "Users can update their own daily_usage" on public.daily_usage;
drop policy if exists "Users can select their own daily_usage" on public.daily_usage;
create policy daily_usage_select_own on public.daily_usage
  for select to authenticated using ((select auth.uid()) = user_id);
revoke insert, update, delete on public.daily_usage from anon, authenticated;
grant select on public.daily_usage to authenticated;
grant all on public.daily_usage to service_role;

-- Purchase verification records must never be writable by a mobile client.
drop policy if exists "Users can delete their own purchase_history" on public.purchase_history;
drop policy if exists "Users can insert their own purchase_history" on public.purchase_history;
drop policy if exists "Users can update their own purchase_history" on public.purchase_history;
drop policy if exists "Users can select their own purchase_history" on public.purchase_history;
create policy purchase_history_select_own on public.purchase_history
  for select to authenticated using ((select auth.uid()) = user_id);
revoke insert, update, delete on public.purchase_history from anon, authenticated;
grant select on public.purchase_history to authenticated;
grant all on public.purchase_history to service_role;

-- Atomic usage consumption prevents concurrent requests from bypassing a daily cap.
create or replace function public.consume_daily_message(p_user_id uuid, p_limit integer)
returns integer
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  consumed integer;
begin
  if p_limit < 1 then
    raise exception 'invalid_daily_limit';
  end if;

  insert into public.daily_usage (user_id, usage_type, date, count, updated_at)
  values (p_user_id, 'messages', current_date, 1, now())
  on conflict (user_id, usage_type, date)
  do update set
    count = public.daily_usage.count + 1,
    updated_at = now()
  where public.daily_usage.count < p_limit
  returning count into consumed;

  if not found then
    return -1;
  end if;
  return consumed;
end;
$$;
revoke all on function public.consume_daily_message(uuid, integer) from public, anon, authenticated;
grant execute on function public.consume_daily_message(uuid, integer) to service_role;

-- Ensure referral codes and rewards are only accessed through their owner or backend.
