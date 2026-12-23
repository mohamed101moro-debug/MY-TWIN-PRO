-- Persistent multi-step agent task runtime.
-- All writes execute through the trusted backend service role; users may only read their own runs.
create table if not exists public.twin_task_runs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    title text not null check (char_length(title) between 1 and 180),
    status text not null default 'pending'
        check (status in ('pending','running','waiting_approval','completed','failed','cancelled')),
    idempotency_key text not null,
    request_fingerprint text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    started_at timestamptz,
    completed_at timestamptz,
    error_code text,
    unique (user_id, idempotency_key)
);

alter table public.twin_task_runs add column if not exists request_fingerprint text;

create table if not exists public.twin_task_steps (
    id uuid primary key default gen_random_uuid(),
    run_id uuid not null references public.twin_task_runs(id) on delete cascade,
    user_id uuid not null references auth.users(id) on delete cascade,
    step_key text not null check (char_length(step_key) between 1 and 64),
    tool_name text not null check (char_length(tool_name) between 1 and 100),
    message text not null check (char_length(message) between 1 and 12000),
    depends_on text[] not null default '{}',
    status text not null default 'pending'
        check (status in ('pending','running','waiting_approval','completed','failed','cancelled')),
    attempts integer not null default 0 check (attempts between 0 and 3),
    approval_id uuid,
    output jsonb,
    error_code text,
    lease_token uuid,
    lease_until timestamptz,
    created_at timestamptz not null default now(),
    started_at timestamptz,
    finished_at timestamptz,
    unique (run_id, step_key)
);

create index if not exists idx_twin_task_runs_user_created
    on public.twin_task_runs(user_id, created_at desc);
create index if not exists idx_twin_task_runs_status
    on public.twin_task_runs(status, updated_at);
create index if not exists idx_twin_task_steps_ready
    on public.twin_task_steps(run_id, status, created_at);
create index if not exists idx_twin_task_steps_approval
    on public.twin_task_steps(user_id, approval_id)
    where approval_id is not null;

alter table public.twin_task_runs enable row level security;
alter table public.twin_task_steps enable row level security;

drop policy if exists twin_task_runs_select_own on public.twin_task_runs;
create policy twin_task_runs_select_own on public.twin_task_runs
    for select to authenticated using (auth.uid() = user_id);
drop policy if exists twin_task_steps_select_own on public.twin_task_steps;
create policy twin_task_steps_select_own on public.twin_task_steps
    for select to authenticated using (auth.uid() = user_id);

revoke all on public.twin_task_runs, public.twin_task_steps from anon, authenticated;
grant select on public.twin_task_runs, public.twin_task_steps to authenticated;
grant all on public.twin_task_runs, public.twin_task_steps to service_role;

create or replace function public.create_twin_task_run(
    p_user_id uuid, p_title text, p_idempotency_key text, p_steps jsonb
) returns jsonb
language plpgsql security definer set search_path = public, pg_temp
as $$
declare
    v_run public.twin_task_runs;
    v_step jsonb;
    v_count integer;
    v_keys text[];
    v_dep text;
    v_fingerprint text;
begin
    if p_user_id is null or p_title is null or char_length(trim(p_title)) not between 1 and 180
       or p_idempotency_key is null or char_length(p_idempotency_key) not between 8 and 128
       or jsonb_typeof(p_steps) <> 'array' then
        raise exception 'invalid_task_run_input' using errcode = '22023';
    end if;
    v_count := jsonb_array_length(p_steps);
    if v_count < 1 or v_count > 32 then
        raise exception 'task_step_count_out_of_range' using errcode = '22023';
    end if;

    select array_agg(value->>'step_key') into v_keys from jsonb_array_elements(p_steps);
    if cardinality(v_keys) <> v_count or array_position(v_keys, null) is not null
       or (select count(distinct item) from unnest(v_keys) as u(item)) <> v_count then
        raise exception 'invalid_or_duplicate_step_keys' using errcode = '22023';
    end if;

    for v_step in select value from jsonb_array_elements(p_steps) loop
        if coalesce(v_step->>'tool_name','') = ''
           or coalesce(v_step->>'message','') = ''
           or jsonb_typeof(coalesce(v_step->'depends_on','[]'::jsonb)) <> 'array' then
            raise exception 'invalid_task_step' using errcode = '22023';
        end if;
        for v_dep in select jsonb_array_elements_text(coalesce(v_step->'depends_on','[]'::jsonb)) loop
            if not (v_dep = any(v_keys)) or v_dep = v_step->>'step_key' then
                raise exception 'invalid_task_dependency' using errcode = '22023';
            end if;
        end loop;
    end loop;

    if exists (
        with recursive edges as (
            select item->>'step_key' as step_key, dep.value as dependency
            from jsonb_array_elements(p_steps) as steps(item)
            cross join lateral jsonb_array_elements_text(coalesce(item->'depends_on','[]'::jsonb)) as dep(value)
        ), walk as (
            select e.step_key as root_key, e.dependency as current_key,
                   array[e.step_key,e.dependency]::text[] as path,
                   e.dependency = e.step_key as cycle
            from edges e
            union all
            select w.root_key, e.dependency, w.path || e.dependency,
                   e.dependency = any(w.path)
            from walk w join edges e on e.step_key = w.current_key
            where not w.cycle
        )
        select 1 from walk where cycle
    ) then
        raise exception 'dependency_cycle' using errcode = '22023';
    end if;

    v_fingerprint := md5(trim(p_title) || ':' || p_steps::text);

    insert into public.twin_task_runs(user_id,title,idempotency_key,request_fingerprint)
    values(p_user_id,trim(p_title),p_idempotency_key,v_fingerprint)
    on conflict(user_id,idempotency_key) do nothing
    returning * into v_run;

    if v_run.id is null then
        select * into v_run from public.twin_task_runs
        where user_id=p_user_id and idempotency_key=p_idempotency_key;
        if v_run.request_fingerprint is distinct from v_fingerprint then
            raise exception 'idempotency_key_reused_with_different_request' using errcode='23505';
        end if;
        return jsonb_build_object('created',false,'run',to_jsonb(v_run));
    end if;

    insert into public.twin_task_steps(run_id,user_id,step_key,tool_name,message,depends_on)
    select v_run.id,p_user_id,item->>'step_key',item->>'tool_name',item->>'message',
           array(select jsonb_array_elements_text(coalesce(item->'depends_on','[]'::jsonb)))
    from jsonb_array_elements(p_steps) as steps(item);

    return jsonb_build_object('created',true,'run',to_jsonb(v_run));
end;
$$;

create or replace function public.claim_next_twin_task_step(
    p_run_id uuid, p_user_id uuid, p_lease_seconds integer default 90
) returns jsonb
language plpgsql security definer set search_path = public, pg_temp
as $$
declare
    v_step public.twin_task_steps;
begin
    if p_lease_seconds not between 15 and 300 then
        raise exception 'invalid_lease_duration' using errcode='22023';
    end if;
    update public.twin_task_steps set status='failed', error_code='lease_retry_exhausted',
        lease_token=null, lease_until=null, finished_at=now()
    where run_id=p_run_id and user_id=p_user_id and status='running'
      and lease_until < now() and attempts >= 3;

    if exists(select 1 from public.twin_task_steps where run_id=p_run_id and status='failed') then
        update public.twin_task_runs set status='failed', error_code='step_retry_exhausted',
            updated_at=now(), completed_at=now()
        where id=p_run_id and user_id=p_user_id;
        return null;
    end if;

    update public.twin_task_runs set status='running', started_at=coalesce(started_at,now()),
        updated_at=now()
    where id=p_run_id and user_id=p_user_id and status in ('pending','running');

    with candidate as (
        select s.id
        from public.twin_task_steps s
        where s.run_id=p_run_id and s.user_id=p_user_id
          and (s.status='pending' or (s.status='running' and s.lease_until < now()))
          and s.attempts < 3
          and not exists (
              select 1 from unnest(s.depends_on) dep
              left join public.twin_task_steps parent
                on parent.run_id=s.run_id and parent.step_key=dep
              where parent.id is null or parent.status <> 'completed'
          )
        order by s.created_at, s.step_key
        for update skip locked
        limit 1
    )
    update public.twin_task_steps s
       set status='running', attempts=s.attempts+1, lease_token=gen_random_uuid(),
           lease_until=now()+make_interval(secs=>p_lease_seconds),
           started_at=coalesce(s.started_at,now()), error_code=null
      from candidate c where s.id=c.id
      returning s.* into v_step;

    if v_step.id is null then
        return null;
    end if;
    return to_jsonb(v_step);
end;
$$;

create or replace function public.transition_twin_task_step(
    p_step_id uuid, p_run_id uuid, p_user_id uuid, p_lease_token uuid,
    p_status text, p_approval_id uuid default null, p_output jsonb default null,
    p_error_code text default null
) returns jsonb
language plpgsql security definer set search_path = public, pg_temp
as $$
declare
    v_step public.twin_task_steps;
    v_run_status text;
begin
    if p_status not in ('completed','waiting_approval','failed') then
        raise exception 'invalid_step_transition' using errcode='22023';
    end if;
    update public.twin_task_steps
       set status=p_status, approval_id=p_approval_id, output=p_output,
           error_code=left(p_error_code,100), lease_token=null, lease_until=null,
           finished_at=case when p_status in ('completed','failed') then now() else null end
     where id=p_step_id and run_id=p_run_id and user_id=p_user_id
       and status='running' and lease_token=p_lease_token
     returning * into v_step;
    if v_step.id is null then
        raise exception 'task_step_lease_lost' using errcode='40001';
    end if;

    if p_status='failed' then
        update public.twin_task_runs set status='failed', error_code=left(p_error_code,100),
            updated_at=now(), completed_at=now()
        where id=p_run_id and user_id=p_user_id;
    elsif p_status='waiting_approval' then
        update public.twin_task_runs set status='waiting_approval', updated_at=now()
        where id=p_run_id and user_id=p_user_id;
    else
        select case
          when exists(select 1 from public.twin_task_steps where run_id=p_run_id and status='failed') then 'failed'
          when exists(select 1 from public.twin_task_steps where run_id=p_run_id and status='waiting_approval') then 'waiting_approval'
          when not exists(select 1 from public.twin_task_steps where run_id=p_run_id and status <> 'completed') then 'completed'
          else 'running'
        end into v_run_status;
        update public.twin_task_runs set status=v_run_status, updated_at=now(),
            completed_at=case when v_run_status in ('completed','failed') then now() else null end
        where id=p_run_id and user_id=p_user_id;
    end if;
    return to_jsonb(v_step);
end;
$$;

create or replace function public.resolve_twin_task_approval_step(
    p_approval_id uuid, p_user_id uuid, p_succeeded boolean,
    p_output jsonb default null, p_error_code text default null
) returns jsonb
language plpgsql security definer set search_path = public, pg_temp
as $$
declare
    v_step public.twin_task_steps;
    v_run_status text;
begin
    update public.twin_task_steps
       set status=case when p_succeeded then 'completed' else 'failed' end,
           output=p_output, error_code=left(p_error_code,100),
           finished_at=now(), approval_id=null
     where approval_id=p_approval_id and user_id=p_user_id
       and status='waiting_approval'
     returning * into v_step;
    if v_step.id is null then
        return null;
    end if;
    select case
      when exists(select 1 from public.twin_task_steps where run_id=v_step.run_id and status='failed') then 'failed'
      when exists(select 1 from public.twin_task_steps where run_id=v_step.run_id and status='waiting_approval') then 'waiting_approval'
      when not exists(select 1 from public.twin_task_steps where run_id=v_step.run_id and status <> 'completed') then 'completed'
      else 'running'
    end into v_run_status;
    update public.twin_task_runs set status=v_run_status, updated_at=now(),
        completed_at=case when v_run_status in ('completed','failed') then now() else null end
    where id=v_step.run_id and user_id=p_user_id;
    return jsonb_build_object('step',to_jsonb(v_step),'run_status',v_run_status);
end;
$$;

create or replace function public.cancel_twin_task_run(p_run_id uuid,p_user_id uuid)
returns boolean
language plpgsql security definer set search_path = public, pg_temp
as $$
declare v_count integer;
begin
    if not exists(select 1 from public.twin_task_runs where id=p_run_id and user_id=p_user_id
                  and status in ('pending','running','waiting_approval')) then
        return false;
    end if;
    if exists(select 1 from public.twin_task_steps where run_id=p_run_id and user_id=p_user_id
              and status='running') then
        return false;
    end if;
    update public.action_approvals set status='denied', resolved_at=now()
     where user_id=p_user_id and id in (
        select approval_id from public.twin_task_steps
        where run_id=p_run_id and user_id=p_user_id and approval_id is not null
     ) and status in ('pending','approved');
    update public.twin_task_steps set status='cancelled',lease_token=null,lease_until=null,
        finished_at=now(),approval_id=null
     where run_id=p_run_id and user_id=p_user_id
       and status in ('pending','running','waiting_approval');
    update public.twin_task_runs set status='cancelled',updated_at=now(),completed_at=now()
     where id=p_run_id and user_id=p_user_id;
    return true;
end;
$$;

revoke all on function public.create_twin_task_run(uuid,text,text,jsonb) from public, anon, authenticated;
revoke all on function public.claim_next_twin_task_step(uuid,uuid,integer) from public, anon, authenticated;
revoke all on function public.transition_twin_task_step(uuid,uuid,uuid,uuid,text,uuid,jsonb,text) from public, anon, authenticated;
revoke all on function public.resolve_twin_task_approval_step(uuid,uuid,boolean,jsonb,text) from public, anon, authenticated;
revoke all on function public.cancel_twin_task_run(uuid,uuid) from public, anon, authenticated;
grant execute on function public.create_twin_task_run(uuid,text,text,jsonb) to service_role;
grant execute on function public.claim_next_twin_task_step(uuid,uuid,integer) to service_role;
grant execute on function public.transition_twin_task_step(uuid,uuid,uuid,uuid,text,uuid,jsonb,text) to service_role;
grant execute on function public.resolve_twin_task_approval_step(uuid,uuid,boolean,jsonb,text) to service_role;
grant execute on function public.cancel_twin_task_run(uuid,uuid) to service_role;
