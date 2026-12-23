-- MyTwin private file persistence.
-- Files are stored as private Storage objects; Postgres stores metadata only.
-- The backend service role performs writes after validating the caller's JWT.

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
    'mytwin-private-files',
    'mytwin-private-files',
    false,
    20971520,
    array[
        'image/jpeg', 'image/png', 'image/webp', 'application/pdf',
        'text/plain', 'text/markdown', 'text/csv', 'application/json',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'application/vnd.openxmlformats-officedocument.presentationml.presentation'
    ]::text[]
)
on conflict (id) do update set
    name = excluded.name,
    public = false,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;

create table if not exists public.user_files (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    bucket_id text not null default 'mytwin-private-files'
        references storage.buckets(id) on delete restrict,
    object_path text not null unique,
    file_name text not null check (char_length(file_name) between 1 and 180),
    mime_type text not null check (mime_type in (
        'image/jpeg', 'image/png', 'image/webp', 'application/pdf',
        'text/plain', 'text/markdown', 'text/csv', 'application/json',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'application/vnd.openxmlformats-officedocument.presentationml.presentation'
    )),
    size_bytes bigint not null check (size_bytes between 1 and 20971520),
    sha256 char(64) not null check (sha256 ~ '^[0-9a-f]{64}$'),
    created_at timestamptz not null default now(),
    constraint user_files_path_is_owner_scoped
        check (split_part(object_path, '/', 1) = user_id::text)
);

create index if not exists idx_user_files_owner_created
    on public.user_files (user_id, created_at desc);

alter table public.user_files enable row level security;
drop policy if exists user_files_select_own on public.user_files;
create policy user_files_select_own
    on public.user_files for select to authenticated
    using ((select auth.uid()) = user_id);

-- No direct client writes: upload, delete and signed URL issuance are mediated
-- by the authenticated backend. The bucket remains private; service_role bypasses
-- Storage RLS only on the server and is never shipped to mobile clients.
revoke all on public.user_files from anon, authenticated;
grant select (id, user_id, file_name, mime_type, size_bytes, sha256, created_at)
    on public.user_files to authenticated;
grant all on public.user_files to service_role;
