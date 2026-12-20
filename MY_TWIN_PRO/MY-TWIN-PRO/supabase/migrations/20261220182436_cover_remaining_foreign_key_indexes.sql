-- Cover the two remaining foreign keys reported by the Supabase performance advisor.
begin;

create index if not exists idx_referral_redemptions_code
    on public.referral_redemptions (code);

create index if not exists idx_twin_task_steps_approval_id
    on public.twin_task_steps (approval_id);

commit;
