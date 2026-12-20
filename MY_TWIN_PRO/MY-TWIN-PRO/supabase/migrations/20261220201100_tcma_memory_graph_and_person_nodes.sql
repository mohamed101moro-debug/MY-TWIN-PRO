-- TCMA persistence contract: restore missing social/graph tables and align model payloads.
-- All new tables remain server-owned: RLS enabled, no client policies/grants.

begin;

alter table public.identity_model
    add column if not exists social_role text,
    add column if not exists religious_identity text,
    add column if not exists cultural_conflicts jsonb not null default '[]'::jsonb,
    add column if not exists source_message text;

alter table public.relationship_memory
    add column if not exists close_circle jsonb not null default '[]'::jsonb,
    add column if not exists sensitive_topics jsonb not null default '[]'::jsonb;

create table if not exists public.person_nodes (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    name text not null,
    specific_name text,
    relationship_type text not null default 'unknown',
    language text not null default 'en',
    aliases jsonb not null default '[]'::jsonb,
    importance_score integer not null default 30 check (importance_score between 0 and 100),
    mention_count integer not null default 1 check (mention_count >= 0),
    first_mentioned timestamptz not null default now(),
    last_mentioned timestamptz not null default now(),
    emotional_associations jsonb not null default '[]'::jsonb,
    sensitive_topics_around_person jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint person_nodes_user_name_key unique (user_id, name),
    constraint person_nodes_user_id_id_key unique (user_id, id)
);

create table if not exists public.person_emotion_links (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    person_id uuid not null,
    emotion text not null,
    emotion_memory_id text,
    created_at timestamptz not null default now(),
    constraint person_emotion_links_person_owner_fkey
        foreign key (user_id, person_id)
        references public.person_nodes(user_id, id) on delete cascade
);

create table if not exists public.memory_graph_nodes (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    memory_id text not null,
    memory_type text not null,
    content_summary text,
    created_at timestamptz not null default now(),
    constraint memory_graph_nodes_owner_memory_key
        unique (user_id, memory_id, memory_type)
);

create table if not exists public.memory_graph_edges (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    source_id text not null,
    source_type text not null,
    target_id text not null,
    target_type text not null,
    relation_type text not null,
    weight real not null default 1.0 check (weight >= 0),
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint memory_graph_edges_owner_relation_key
        unique (user_id, source_id, target_id, relation_type)
);

create index if not exists idx_person_nodes_owner_importance
    on public.person_nodes (user_id, importance_score desc);
create index if not exists idx_person_emotion_links_owner_person
    on public.person_emotion_links (user_id, person_id);
create index if not exists idx_memory_graph_nodes_owner_type
    on public.memory_graph_nodes (user_id, memory_type);
create index if not exists idx_memory_graph_edges_owner_source
    on public.memory_graph_edges (user_id, source_id);
create index if not exists idx_memory_graph_edges_owner_target
    on public.memory_graph_edges (user_id, target_id);

alter table public.person_nodes enable row level security;
alter table public.person_emotion_links enable row level security;
alter table public.memory_graph_nodes enable row level security;
alter table public.memory_graph_edges enable row level security;

revoke all on table
    public.person_nodes,
    public.person_emotion_links,
    public.memory_graph_nodes,
    public.memory_graph_edges
from public, anon, authenticated;

grant all on table
    public.person_nodes,
    public.person_emotion_links,
    public.memory_graph_nodes,
    public.memory_graph_edges
to service_role;

comment on table public.person_nodes is
    'Server-owned per-user social graph nodes for TCMA.';
comment on table public.person_emotion_links is
    'Server-owned emotion associations for an owner-scoped person node.';
comment on table public.memory_graph_nodes is
    'Server-owned per-user TCMA memory graph nodes.';
comment on table public.memory_graph_edges is
    'Server-owned per-user TCMA memory graph edges.';

commit;
