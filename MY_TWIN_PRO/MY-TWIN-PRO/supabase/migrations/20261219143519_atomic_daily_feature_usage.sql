-- Atomic, server-only daily feature consumption.
-- Mirrors consume_daily_message while keeping each feature in its own usage bucket.
create or replace function public.consume_daily_feature(
    p_user_id uuid,
    p_feature text,
    p_limit integer
)
returns integer
language plpgsql
security definer
set search_path = public, pg_temp
as $function$
declare
    consumed integer;
begin
    if p_limit < 1 then
        raise exception 'invalid_daily_feature_limit';
    end if;
    if p_feature is null or p_feature !~ '^[a-z0-9_]{1,64}$' then
        raise exception 'invalid_daily_feature_name';
    end if;

    insert into public.daily_usage (user_id, usage_type, date, count, updated_at)
    values (p_user_id, 'feature:' || p_feature, timezone('utc', now())::date, 1, now())
    on conflict (user_id, usage_type, date)
    do update
       set count = public.daily_usage.count + 1,
           updated_at = now()
     where public.daily_usage.count < p_limit
    returning count into consumed;

    if not found then
        return -1;
    end if;
    return consumed;
end;
$function$;

revoke all on function public.consume_daily_feature(uuid, text, integer) from public, anon, authenticated;
grant execute on function public.consume_daily_feature(uuid, text, integer) to service_role;
comment on function public.consume_daily_feature(uuid, text, integer)
    is 'Atomically consumes one daily feature unit for a user; service-role only.';
