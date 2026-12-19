-- Persist trial eligibility across workers and deployments.
alter table public.profiles
    add column if not exists trial_used boolean not null default false,
    add column if not exists trial_started_at timestamptz,
    add column if not exists trial_expires_at timestamptz;

create index if not exists idx_profiles_trial_expiry
    on public.profiles (trial_expires_at)
    where trial_used = true;
