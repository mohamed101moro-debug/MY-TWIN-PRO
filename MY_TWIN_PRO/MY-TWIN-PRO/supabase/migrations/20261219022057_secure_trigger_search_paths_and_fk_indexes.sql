-- Harden trigger function name resolution and cover reported foreign keys.
alter function public.calculate_session_duration() set search_path = public, pg_temp;
alter function public.update_twin_session_stats() set search_path = public, pg_temp;

create index if not exists idx_identity_model_user_id_fk
  on public.identity_model (user_id);
create index if not exists idx_relationship_memory_user_id_fk
  on public.relationship_memory (user_id);
create index if not exists idx_user_explorer_passes_user_id_fk
  on public.user_explorer_passes (user_id);
create index if not exists idx_user_files_bucket_id_fk
  on public.user_files (bucket_id);
