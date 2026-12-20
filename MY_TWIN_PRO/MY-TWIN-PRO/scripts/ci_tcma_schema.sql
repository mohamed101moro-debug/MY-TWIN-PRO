-- Disposable CI-only TCMA integration schema.
-- This is intentionally NOT a replacement for the production migration history.
-- It models only the persisted contracts exercised by backend/tests/test_tcma_*.
-- Run only against the Supabase CLI local stack in GitHub Actions.

BEGIN;

CREATE TABLE IF NOT EXISTS public.profiles (
    id uuid PRIMARY KEY,
    status text NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'pending_deletion', 'banned', 'suspended'))
);

CREATE TABLE IF NOT EXISTS public.action_approvals (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    status text NOT NULL DEFAULT 'pending',
    resolved_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.twin_task_runs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    title text NOT NULL,
    status text NOT NULL DEFAULT 'pending',
    idempotency_key text NOT NULL,
    request_fingerprint text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    completed_at timestamptz,
    error_code text,
    CONSTRAINT ci_twin_task_runs_user_idempotency_key UNIQUE (user_id, idempotency_key),
    CONSTRAINT ci_twin_task_runs_id_user_key UNIQUE (id, user_id)
);

CREATE TABLE IF NOT EXISTS public.twin_task_steps (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid NOT NULL,
    user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    step_key text NOT NULL,
    tool_name text NOT NULL,
    message text NOT NULL,
    depends_on text[] NOT NULL DEFAULT '{}',
    status text NOT NULL DEFAULT 'pending',
    attempts integer NOT NULL DEFAULT 0,
    approval_id uuid REFERENCES public.action_approvals(id) ON DELETE SET NULL,
    output jsonb,
    error_code text,
    lease_token uuid,
    lease_until timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    finished_at timestamptz,
    CONSTRAINT ci_twin_task_steps_run_key UNIQUE (run_id, step_key),
    CONSTRAINT ci_twin_task_steps_run_owner_fkey
        FOREIGN KEY (run_id, user_id)
        REFERENCES public.twin_task_runs(id, user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS public.emotional_memory (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id text NOT NULL,
    expressed_text text,
    expressed_emotion text,
    real_emotion text,
    intensity real DEFAULT 0.5,
    confidence real DEFAULT 0.5,
    valence real DEFAULT 0.0,
    trigger text,
    cultural_context text,
    arabic_category text,
    person_links jsonb,
    importance real DEFAULT 0.5,
    created_at timestamptz DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.identity_model (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    self_view text,
    traits jsonb DEFAULT '[]'::jsonb,
    family_role text,
    core_values jsonb DEFAULT '[]'::jsonb,
    aspirations jsonb DEFAULT '[]'::jsonb,
    fears jsonb DEFAULT '[]'::jsonb,
    created_at timestamptz DEFAULT now(),
    social_role text,
    religious_identity text,
    cultural_conflicts jsonb NOT NULL DEFAULT '[]'::jsonb,
    source_message text
);

CREATE TABLE IF NOT EXISTS public.relationship_memory (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    trust real DEFAULT 50,
    openness real DEFAULT 50,
    attachment real DEFAULT 30,
    comfort real DEFAULT 50,
    bond_level real DEFAULT 0,
    stage text DEFAULT 'stranger',
    interaction_count integer DEFAULT 0,
    created_at timestamptz DEFAULT now(),
    updated_at timestamptz DEFAULT now(),
    close_circle jsonb NOT NULL DEFAULT '[]'::jsonb,
    sensitive_topics jsonb NOT NULL DEFAULT '[]'::jsonb
);

CREATE TABLE IF NOT EXISTS public.memory_graph_nodes (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    memory_id text NOT NULL,
    memory_type text NOT NULL,
    content_summary text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT memory_graph_nodes_owner_memory_key
        UNIQUE (user_id, memory_id, memory_type)
);

CREATE TABLE IF NOT EXISTS public.memory_graph_edges (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    source_id text NOT NULL,
    source_type text NOT NULL,
    target_id text NOT NULL,
    target_type text NOT NULL,
    relation_type text NOT NULL,
    weight real NOT NULL DEFAULT 1.0 CHECK (weight >= 0),
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT memory_graph_edges_owner_relation_key
        UNIQUE (user_id, source_id, target_id, relation_type)
);

CREATE TABLE IF NOT EXISTS public.person_nodes (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    name text NOT NULL,
    specific_name text,
    relationship_type text NOT NULL DEFAULT 'unknown',
    language text NOT NULL DEFAULT 'en',
    aliases jsonb NOT NULL DEFAULT '[]'::jsonb,
    importance_score integer NOT NULL DEFAULT 30 CHECK (importance_score BETWEEN 0 AND 100),
    mention_count integer NOT NULL DEFAULT 1 CHECK (mention_count >= 0),
    first_mentioned timestamptz NOT NULL DEFAULT now(),
    last_mentioned timestamptz NOT NULL DEFAULT now(),
    emotional_associations jsonb NOT NULL DEFAULT '[]'::jsonb,
    sensitive_topics_around_person jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT person_nodes_user_name_key UNIQUE (user_id, name),
    CONSTRAINT person_nodes_user_id_id_key UNIQUE (user_id, id)
);

CREATE TABLE IF NOT EXISTS public.person_emotion_links (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    person_id uuid NOT NULL,
    emotion text NOT NULL,
    emotion_memory_id text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT person_emotion_links_person_owner_fkey
        FOREIGN KEY (user_id, person_id)
        REFERENCES public.person_nodes(user_id, id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS public.raw_conversation_archive (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id text NOT NULL,
    content text NOT NULL,
    role text NOT NULL,
    emotion_primary text,
    emotion_intensity real,
    detected_intent text,
    conversation_id text,
    language text DEFAULT 'ar',
    metadata jsonb DEFAULT '{}'::jsonb,
    created_at timestamptz DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.user_knowledge_state (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id text NOT NULL,
    concept text NOT NULL,
    mastery real DEFAULT 0.0,
    updated_at timestamptz DEFAULT now()
);

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'profiles', 'action_approvals', 'twin_task_runs', 'twin_task_steps',
        'emotional_memory', 'identity_model', 'relationship_memory',
        'memory_graph_nodes', 'memory_graph_edges', 'person_nodes',
        'person_emotion_links', 'raw_conversation_archive', 'user_knowledge_state'
    ] LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('GRANT ALL PRIVILEGES ON TABLE public.%I TO service_role', t);
    END LOOP;
END $$;

GRANT USAGE ON SCHEMA public TO service_role;
NOTIFY pgrst, 'reload schema';

COMMIT;
