-- Make referral redemption and both rewards one atomic, idempotent transaction.
create or replace function public.redeem_referral(
  p_referred_user_id uuid,
  p_code text
)
returns jsonb
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_referrer_id uuid;
  v_redemption_id uuid;
  v_code text := upper(btrim(coalesce(p_code, '')));
begin
  select user_id into v_referrer_id
  from public.referral_codes
  where code = v_code
  for update;

  if v_referrer_id is null then
    return jsonb_build_object('success', false, 'reason', 'invalid_code');
  end if;

  if v_referrer_id = p_referred_user_id then
    return jsonb_build_object('success', false, 'reason', 'self_referral');
  end if;

  insert into public.referral_redemptions (referrer_id, referred_user_id, code)
  values (v_referrer_id, p_referred_user_id, v_code)
  on conflict (referred_user_id) do nothing
  returning id into v_redemption_id;

  if v_redemption_id is null then
    return jsonb_build_object('success', false, 'reason', 'already_redeemed');
  end if;

  insert into public.referral_rewards (user_id, type, amount, description)
  values
    (v_referrer_id, 'points', 100, 'إحالة جديدة'),
    (p_referred_user_id, 'messages', 10, 'مكافأة استخدام كود إحالة');

  return jsonb_build_object(
    'success', true,
    'redemption_id', v_redemption_id,
    'referrer_id', v_referrer_id,
    'points_granted', 100,
    'messages_granted', 10
  );
end;
$$;

revoke all on function public.redeem_referral(uuid, text) from public, anon, authenticated;
grant execute on function public.redeem_referral(uuid, text) to service_role;
