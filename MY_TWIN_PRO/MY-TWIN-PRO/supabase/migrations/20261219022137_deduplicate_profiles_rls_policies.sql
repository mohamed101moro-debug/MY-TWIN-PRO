-- Replace overlapping legacy PUBLIC policies with explicit authenticated owner policies.
drop policy if exists "Users can delete their own profile" on public.profiles;
drop policy if exists "Enable insert for authenticated users" on public.profiles;
drop policy if exists "Users can view their own profile" on public.profiles;
drop policy if exists "Users can update their own profile" on public.profiles;

drop policy if exists profiles_self_select on public.profiles;
drop policy if exists profiles_self_insert on public.profiles;
drop policy if exists profiles_self_update on public.profiles;
drop policy if exists profiles_self_delete on public.profiles;

create policy profiles_self_select
  on public.profiles for select to authenticated
  using ((select auth.uid()) = id);
create policy profiles_self_insert
  on public.profiles for insert to authenticated
  with check ((select auth.uid()) = id);
create policy profiles_self_update
  on public.profiles for update to authenticated
  using ((select auth.uid()) = id)
  with check ((select auth.uid()) = id);
create policy profiles_self_delete
  on public.profiles for delete to authenticated
  using ((select auth.uid()) = id);
